#!/usr/bin/env python3
"""
ProxyAI — universal LLM proxy server.
Passes every HTTP request to Claude, executes its instructions, returns the result.
"""

import os
import subprocess
import sys
import json
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path

# Install dependencies on first run if missing
try:
    import anthropic, fastapi, uvicorn, multipart
except ImportError:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "anthropic", "fastapi", "uvicorn", "python-multipart"])

import anthropic
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

BASE_DIR   = Path(__file__).parent
MODEL      = "claude-sonnet-4-6"
MAX_TOKENS = 8192
MAX_TURNS  = 20  # safety limit on LLM round-trips per request

# ---------------------------------------------------------------------------
# Startup — load framework files once
# ---------------------------------------------------------------------------

def _read_optional(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else ""

PROTOCOL_MD = (BASE_DIR / "protocol.md").read_text(encoding="utf-8")

# ---------------------------------------------------------------------------
# API key — env var or api.key file in project root
# ---------------------------------------------------------------------------

_key_file = BASE_DIR / "api.key"
if not os.environ.get("ANTHROPIC_API_KEY") and _key_file.exists():
    os.environ["ANTHROPIC_API_KEY"] = _key_file.read_text(encoding="utf-8").strip()

# ---------------------------------------------------------------------------
# App and Anthropic client
# ---------------------------------------------------------------------------

client = anthropic.Anthropic()

@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_schema()
    yield

app = FastAPI(lifespan=lifespan)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def load_context(path: str) -> tuple:
    """Return (root_md, section_md, db_path, template) for the given request path.

    First segment  → app directory (e.g. /todos/... → BASE_DIR/todos/)
    Second segment → optional section md (e.g. /todos/archive/... → todos/archive/archive.md)
    template       → contents of app's template.html if present, else ""
    """
    segments = [s for s in path.strip("/").split("/") if s]
    app_name    = segments[0] if segments else ""
    section_name = segments[1] if len(segments) > 1 else ""

    if not app_name:
        return "", "", BASE_DIR / "app.db", ""

    app_path = BASE_DIR / app_name
    root_md  = _read_optional(app_path / "root.md")
    section_md = (
        _read_optional(app_path / section_name / f"{section_name}.md")
        if section_name else ""
    )
    template = _read_optional(app_path / "template.html")
    return root_md, section_md, app_path / "app.db", template


def build_system(root_md: str, section_md: str, template: str = "") -> str:
    parts = [p for p in [PROTOCOL_MD, root_md, section_md] if p]
    system = "\n\n---\n\n".join(parts)
    if template:
        system += (
            "\n\n---\n\n## Page Template\n\n"
            "A base HTML template is provided for this app. "
            "For `html` actions, output **only** the inner content that replaces "
            "the `{{content}}` placeholder — do not output a full HTML document, "
            "`<html>`, `<head>`, or `<body>` tags.\n\n"
            "```html\n" + template + "\n```"
        )
    return system


def cached_system(system_text: str) -> list:
    """Wrap system prompt in a cache_control block.

    Anthropic will cache this content for 5 minutes.  Cache hits are billed
    at ~10 % of normal input-token cost and do NOT consume the input-token
    rate-limit bucket, which prevents 429 errors on repeated requests.
    """
    return [{"type": "text", "text": system_text, "cache_control": {"type": "ephemeral"}}]


async def parse_body(request: Request, app_path: Path = None) -> dict:
    import uuid as _uuid
    ct = request.headers.get("content-type", "")

    # Multipart: parse form directly — never read raw binary into memory
    if "multipart/form-data" in ct:
        try:
            form = await request.form()
            result = {}
            for key, value in form.items():
                if hasattr(value, "read"):  # UploadFile
                    if app_path and getattr(value, "filename", None):
                        uploads_dir = app_path / "uploads"
                        uploads_dir.mkdir(exist_ok=True)
                        ext = Path(value.filename).suffix.lower() or ".bin"
                        saved_name = f"{_uuid.uuid4().hex}{ext}"
                        content = await value.read()
                        (uploads_dir / saved_name).write_bytes(content)
                        result[key] = {
                            "filename": saved_name,
                            "url": f"/{app_path.name}/uploads/{saved_name}",
                            "original_name": value.filename,
                            "content_type": value.content_type,
                            "size": len(content),
                        }
                else:
                    result[key] = value
            return result
        except Exception:
            return {}

    # For JSON and URL-encoded forms, read raw body
    raw = await request.body()
    if not raw:
        return {}

    if "application/json" in ct:
        try:
            return json.loads(raw)
        except Exception:
            return {}

    if "application/x-www-form-urlencoded" in ct:
        try:
            return dict(await request.form())
        except Exception:
            pass
        from urllib.parse import parse_qs
        parsed = parse_qs(raw.decode("utf-8", errors="ignore"))
        if parsed:
            return {k: v[0] if len(v) == 1 else v for k, v in parsed.items()}

    # Last resort: try JSON then url-encoded
    try:
        return json.loads(raw)
    except Exception:
        pass
    from urllib.parse import parse_qs
    parsed = parse_qs(raw.decode("utf-8", errors="ignore"))
    return {k: v[0] if len(v) == 1 else v for k, v in parsed.items()} if parsed else {}


def run_actions(actions: list, db: sqlite3.Connection, request_ctx: dict):
    """
    Execute a list of actions in order.

    Returns:
        results  — dict of non-terminal results to send back to the LLM
        terminal — None, or ("html", content) or ("redirect", url, status)
        cookies  — list of set_cookie entries collected from this batch
    """
    results  = {}
    cookies  = []
    terminal = None

    for action in actions:
        kind = action.get("action")

        if kind == "query":
            query_results = {}
            for stmt in action.get("statements", []):
                sid = stmt.get("id", "result")
                try:
                    cur = db.execute(stmt["sql"])
                    query_results[sid] = [dict(row) for row in cur.fetchall()]
                except Exception as exc:
                    query_results[sid] = {"error": str(exc)}
            results["query_results"] = query_results

        elif kind == "schema":
            schema_results = {}
            for table in action.get("tables", []):
                try:
                    cur = db.execute(f"PRAGMA table_info({table})")
                    schema_results[table] = [dict(row) for row in cur.fetchall()]
                except Exception as exc:
                    schema_results[table] = {"error": str(exc)}
            results["schema_results"] = schema_results

        elif kind == "execute":
            # Single namespace so imports and assignments are all visible post-exec
            ns = {"__builtins__": __builtins__, "db": db, "request": request_ctx, "result": None, "BASE_DIR": str(BASE_DIR)}
            try:
                exec(action.get("code", ""), ns)
                db.commit()
                results["execute_result"] = ns["result"]
            except Exception as exc:
                results["execute_result"] = {"error": str(exc)}

        elif kind == "set_cookie":
            cookies.extend(action.get("cookies", []))

        elif kind == "html":
            terminal = ("html", action.get("content", ""))
            break

        elif kind == "json":
            terminal = ("json", action.get("data", {}))
            break

        elif kind == "redirect":
            terminal = ("redirect", action.get("url", "/"), action.get("status", 302))
            break

        elif kind == "done":
            terminal = ("done",)
            break

    return results, terminal, cookies


def extract_json(text: str) -> str:
    """Extract the first JSON object from the LLM response, handling code fences and preamble."""
    import re
    text = text.strip()
    # Find the first ```json ... ``` or ``` ... ``` block
    m = re.search(r'```(?:json)?\s*\n([\s\S]*?)\n\s*```', text)
    if m:
        return m.group(1).strip()
    # Fallback: find the first complete { ... } block
    start = text.find("{")
    end   = text.rfind("}")
    if start != -1 and end > start:
        return text[start:end + 1]
    return text


def attach_cookies(response, cookies: list):
    for c in cookies:
        response.set_cookie(
            key=c["name"],
            value=c["value"],
            httponly=c.get("httponly", False),
            secure=c.get("secure", False),
            max_age=c.get("max_age"),
            path=c.get("path", "/"),
            samesite=c.get("samesite", "lax"),
        )
    return response


# ---------------------------------------------------------------------------
# Startup — ask the LLM to initialise the database schema
# ---------------------------------------------------------------------------

async def init_schema():
    """Scan BASE_DIR for app subdirectories (those with root.md) and init each schema."""
    for app_path in sorted(BASE_DIR.iterdir()):
        if app_path.is_dir() and (app_path / "root.md").exists():
            await _init_app_schema(app_path)
            await _init_app_template(app_path)


async def _init_app_template(app_path: Path):
    """Generate a base HTML template for the app if one does not already exist."""
    template_path = app_path / "template.html"
    if template_path.exists():
        return

    root_md = (app_path / "root.md").read_text(encoding="utf-8")

    llm_response = client.messages.create(
        model=MODEL,
        max_tokens=2048,
        system=root_md,
        messages=[{
            "role": "user",
            "content": (
                "Generate a base HTML template for this application. "
                "Output ONLY raw HTML — no JSON, no markdown fences, no explanation. "
                "Requirements: complete HTML document with <!DOCTYPE html>, <html>, <head>, <body>. "
                "Include <script src=\"https://cdn.tailwindcss.com\"></script> in <head>. "
                "Apply the app's color scheme and global UI conventions. "
                "Include a {{content}} placeholder inside a <main> element where page content will be injected. "
                "Keep it minimal — global layout and styling only, no page-specific content."
            ),
        }],
    )

    import re as _re
    html = llm_response.content[0].text.strip()
    html = _re.sub(r"^```\w*\n", "", html)
    html = _re.sub(r"\n```$", "", html).strip()

    template_path.write_text(html, encoding="utf-8")
    print(f"Template generated for {app_path.name}")


async def _init_app_schema(app_path: Path):
    # Skip if the database already has user tables — avoids burning tokens on every server reload
    db_path = app_path / "app.db"
    if db_path.exists():
        _chk = sqlite3.connect(str(db_path))
        try:
            _tables = _chk.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
            if _tables:
                print(f"Schema already exists for {app_path.name} ({[r[0] for r in _tables]}), skipping init")
                return
        finally:
            _chk.close()

    root_md  = (app_path / "root.md").read_text(encoding="utf-8")
    system   = build_system(root_md, "")
    messages = [{
        "role":    "user",
        "content": "Initialise the database schema. Create all tables required by the application using CREATE TABLE IF NOT EXISTS. Use execute actions. When done, emit a done action.",
    }]

    db = sqlite3.connect(str(db_path))
    db.row_factory = sqlite3.Row

    try:
        for _ in range(MAX_TURNS):
            llm_response = client.messages.create(
                model=MODEL,
                max_tokens=MAX_TOKENS,
                system=cached_system(system),
                messages=messages,
            )

            text = llm_response.content[0].text
            messages.append({"role": "assistant", "content": text})

            try:
                data = json.loads(extract_json(text))
            except json.JSONDecodeError:
                print(f"Schema init error ({app_path.name}): LLM returned invalid JSON")
                print(text)
                return

            results, terminal, _ = run_actions(data.get("actions", []), db, {})

            if terminal:
                print(f"Schema init complete: {app_path.name}")
                return

            messages.append({"role": "user", "content": json.dumps(results)})

        print(f"Schema init error ({app_path.name}): exceeded maximum turns")
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Main route — catches every request
# ---------------------------------------------------------------------------

@app.api_route(
    "/{full_path:path}",
    methods=["GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS"],
)
async def handle(request: Request, full_path: str):
    path = "/" + full_path

    # Serve uploaded files directly without involving the LLM
    path_parts = [p for p in path.strip("/").split("/") if p]
    if len(path_parts) >= 3 and path_parts[1] == "uploads":
        upload_file = BASE_DIR / path_parts[0] / "uploads" / "/".join(path_parts[2:])
        if upload_file.exists() and upload_file.is_file():
            from fastapi.responses import FileResponse
            return FileResponse(upload_file)

    root_md, section_md, db_path, template = load_context(path)
    app_path = db_path.parent
    system   = build_system(root_md, section_md, template)
    body     = await parse_body(request, app_path)
    req_ctx = {
        "method":  request.method,
        "path":    path,
        "params":  dict(request.query_params),
        "body":    body,
        "cookies": dict(request.cookies),
    }

    req_json = json.dumps(req_ctx)
    with open(BASE_DIR / "proxy.log", "a", encoding="utf-8") as _log:
        _log.write(f"{request.method} {path} | body keys: {list(body.keys())} | req bytes: {len(req_json.encode())}\n")
        for k, v in body.items():
            _log.write(f"  body[{k!r}]: type={type(v).__name__} len={len(str(v))}\n")

    messages        = [{"role": "user", "content": req_json}]
    pending_cookies: list = []
    total_in = total_out = cache_read = cache_write = turns = 0

    db = sqlite3.connect(str(db_path))
    db.row_factory = sqlite3.Row

    try:
        for _ in range(MAX_TURNS):
            llm_response = client.messages.create(
                model=MODEL,
                max_tokens=MAX_TOKENS,
                system=cached_system(system),
                messages=messages,
            )

            u = llm_response.usage
            total_in    += u.input_tokens
            total_out   += u.output_tokens
            cache_read  += getattr(u, "cache_read_input_tokens", 0)
            cache_write += getattr(u, "cache_creation_input_tokens", 0)
            turns       += 1

            text = llm_response.content[0].text
            messages.append({"role": "assistant", "content": text})

            try:
                data = json.loads(extract_json(text))
            except json.JSONDecodeError:
                from fastapi.responses import PlainTextResponse
                return PlainTextResponse(f"LLM returned invalid JSON:\n\n{text}", status_code=500)

            results, terminal, new_cookies = run_actions(data.get("actions", []), db, req_ctx)
            pending_cookies.extend(new_cookies)

            if terminal:
                with open(BASE_DIR / "proxy.log", "a", encoding="utf-8") as _log:
                    _log.write(
                        f"  tokens | in={total_in} out={total_out} "
                        f"cache_read={cache_read} cache_write={cache_write} turns={turns}\n"
                    )
                if terminal[0] == "html":
                    html_content = terminal[1]
                    if template:
                        html_content = template.replace("{{content}}", html_content)
                    return attach_cookies(HTMLResponse(html_content), pending_cookies)
                elif terminal[0] == "json":
                    from fastapi.responses import JSONResponse
                    return attach_cookies(JSONResponse(terminal[1]), pending_cookies)
                elif terminal[0] == "redirect":
                    return attach_cookies(
                        RedirectResponse(url=terminal[1], status_code=terminal[2]),
                        pending_cookies,
                    )
                else:  # done — not meaningful for a browser request
                    return HTMLResponse("", status_code=204)

            messages.append({"role": "user", "content": json.dumps(results)})

        return HTMLResponse(
            "<html><body><p>Server error: request exceeded maximum LLM turns.</p></body></html>",
            status_code=500,
        )

    except Exception:
        from fastapi.responses import PlainTextResponse
        import traceback
        return PlainTextResponse(traceback.format_exc(), status_code=500)

    finally:
        db.close()


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    uvicorn.run("proxy:app", host="0.0.0.0", port=8000, reload=True)
