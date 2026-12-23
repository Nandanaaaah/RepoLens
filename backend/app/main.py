"""Local FastAPI app. Raw ZIP streaming avoids multipart temporary extraction."""
import asyncio
from collections import OrderedDict, deque
from contextlib import asynccontextmanager
import io
import os
import re
import secrets
import json
from pathlib import Path
import subprocess
import sys
import time
import tempfile
import uuid
import zipfile

from fastapi import FastAPI, HTTPException, Request, Query
from fastapi.responses import Response, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .config import HOSTED, LIMITS
from .services.report_generator import export_json, export_html
from .services.ollama_client import local_explanation

ROOT = Path(__file__).resolve().parents[2]
@asynccontextmanager
async def lifespan(app):
    async def reaper():
        while True:
            await asyncio.sleep(60)
            cleanup()
    task = asyncio.create_task(reaper())
    try:
        yield
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

app = FastAPI(title="RepoLens", version="0.4.0", lifespan=lifespan)
allowed_hosts = ["localhost", "127.0.0.1", "testserver", "[::1]"]
if HOSTED:
    external = os.getenv("RENDER_EXTERNAL_HOSTNAME") or os.getenv("REPOLENS_PUBLIC_HOST")
    if external:
        allowed_hosts.append(external)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts)
store = OrderedDict()
analysis_lock = asyncio.Lock()
TTL = 600 if HOSTED else 3600
MAX_RESULTS = 2 if HOSTED else 3
recent_analyses = deque()
recent_sessions = OrderedDict()
COOKIE = "repolens_session"

@app.middleware("http")
async def privacy_headers(request, call_next):
    if HOSTED:
        token = request.cookies.get(COOKIE, "")
        new_token = not re.fullmatch(r"[A-Za-z0-9_-]{43}", token)
        request.state.owner = secrets.token_urlsafe(32) if new_token else token
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            origin = request.headers.get("origin")
            if request.headers.get("sec-fetch-site") == "cross-site" or (
                origin and origin != f"https://{request.headers.get('host')}"
            ):
                return JSONResponse({"detail": "Cross-site requests are not accepted."}, status_code=403)
    else:
        request.state.owner = ""
        new_token = False
    response = await call_next(request)
    if HOSTED and new_token:
        response.set_cookie(COOKIE, request.state.owner, httponly=True,
                            secure=True, samesite="strict", path="/")
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
    if HOSTED:
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
    return response

def admit_analysis(request):
    if analysis_lock.locked():
        raise HTTPException(429, "Another analysis is running. Please try again shortly.")
    if not HOSTED:
        return
    now = time.monotonic()
    while recent_analyses and now - recent_analyses[0] >= 60:
        recent_analyses.popleft()
    owner = request.state.owner
    if owner not in recent_sessions and len(recent_sessions) >= 256:
        recent_sessions.popitem(last=False)
    attempts = recent_sessions.setdefault(owner, deque())
    while attempts and now - attempts[0] >= 60:
        attempts.popleft()
    if len(recent_analyses) >= 12 or len(attempts) >= 4:
        raise HTTPException(429, "Analysis rate limit reached. Try again in a minute.")
    recent_analyses.append(now)
    attempts.append(now)
    recent_sessions.move_to_end(owner)

def cleanup():
    now = time.monotonic()
    for key in list(store):
        if now - store[key][0] > TTL:
            del store[key]
    while len(store) > MAX_RESULTS:
        store.popitem(last=False)

def get_result(key, request):
    cleanup()
    if key not in store or store[key][2] != request.state.owner:
        raise HTTPException(404, "Analysis expired or not found.")
    return store[key][1]

def execute_worker(data, name):
    try:
        args = [sys.executable, "-m", "backend.app.worker", name]
        if isinstance(data, Path):
            args.append(str(data))
        proc = subprocess.run(args, input=None if isinstance(data, Path) else data,
                              capture_output=True, timeout=LIMITS.timeout,
                              cwd=ROOT, check=False)
        if proc.returncode:
            raise HTTPException(422, "Analysis worker stopped. Repository may exceed parser resource limits.")
        payload = json.loads(proc.stdout)
    except subprocess.TimeoutExpired:
        raise HTTPException(408, f"Analysis exceeded the {LIMITS.timeout} second timeout.")
    except (ValueError, OSError):
        raise HTTPException(422, "Could not read the analysis worker result.")
    if "error" in payload:
        raise HTTPException(422, payload["error"])
    return payload["result"]

async def analyze(data, name, owner, prefiltered=0, oversized=0):
    # The caller holds analysis_lock for the entire upload and analysis.
    result = await asyncio.to_thread(execute_worker, data, name[:120])
    if prefiltered:
        result["stats"]["skipped"] += prefiltered
        result["warnings"].append(f"Folder selection skipped {prefiltered:,} files before upload (unsupported, ignored or oversized).")
    if oversized:
        result["warnings"].append(f"{oversized:,} supported source files exceeded the per-file size limit and were omitted.")
    key = uuid.uuid4().hex
    result["id"] = key
    if HOSTED:
        for old_key in list(store):
            if store[old_key][2] == owner:
                del store[old_key]
    store[key] = (time.monotonic(), result, owner)
    cleanup()
    return result

@app.get("/api/health")
def health():
    return {"status": "ok", "version": "0.4.0", "mode": "hosted" if HOSTED else "local",
            "limits": {"archive_bytes": LIMITS.archive_bytes, "source_bytes": LIMITS.source_bytes,
                       "file_bytes": LIMITS.file_bytes, "files": LIMITS.python_files},
            "ttl_seconds": TTL}

@app.post("/api/analyses")
async def upload(request: Request, name: str = Query("repository.zip", max_length=120),
                 prefiltered: int = Query(0, ge=0, le=1_000_000),
                 oversized: int = Query(0, ge=0, le=1_000_000), consent: bool = Query(False)):
    if HOSTED and not consent:
        raise HTTPException(400, "Confirm consent to send non-sensitive source to the hosted analysis service.")
    if request.headers.get("content-type", "").split(";")[0] not in {"application/zip", "application/octet-stream", "application/x-zip-compressed"}:
        raise HTTPException(415, "Send a ZIP archive as application/zip.")
    if oversized > prefiltered:
        raise HTTPException(422, "Invalid folder skip counts.")
    length = request.headers.get("content-length")
    too_large = f"ZIP exceeds {LIMITS.archive_bytes // 1024**2} MiB. Choose the project folder instead to skip datasets and generated files."
    if length and (not length.isdecimal() or int(length) > LIMITS.archive_bytes):
        raise HTTPException(413, too_large)
    # Store the compressed archive temporarily, without unpacking its contents.
    # The file must be closed before the worker opens it on Windows.
    admit_analysis(request)
    async with analysis_lock:
        with tempfile.TemporaryDirectory(prefix="repolens-") as directory:
            path = Path(directory) / "repository.zip"
            total = 0
            try:
                async with asyncio.timeout(45 if HOSTED else 180):
                    with path.open("wb") as output:
                        async for chunk in request.stream():
                            total += len(chunk)
                            if total > LIMITS.archive_bytes:
                                raise HTTPException(413, too_large)
                            output.write(chunk)
            except TimeoutError:
                raise HTTPException(408, "Upload timed out.")
            return await analyze(path, name.removesuffix(".zip"), request.state.owner, prefiltered, oversized)

@app.post("/api/demo")
async def demo(request: Request, example: str = Query("shop", pattern="^(shop|web)$")):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        root = ROOT / "examples" / example
        for path in sorted(root.rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                archive.write(path, path.relative_to(root))
    admit_analysis(request)
    async with analysis_lock:
        return await analyze(buffer.getvalue(), "sample-" + example, request.state.owner)

@app.get("/api/analyses/{key}")
def result(key: str, request: Request):
    return get_result(key, request)

@app.get("/api/analyses/{key}/modules/{module_id:path}")
def module(key: str, module_id: str, request: Request):
    return find_module(key, module_id, request)

def find_module(key, module_id, request):
    for mod in get_result(key, request)["modules"]:
        if mod["id"] == module_id:
            return mod
    raise HTTPException(404, "Module not found.")

@app.get("/api/analyses/{key}/impact/{module_id:path}")
def module_impact(key: str, module_id: str, request: Request):
    return find_module(key, module_id, request)["impact"]

@app.post("/api/analyses/{key}/explain")
async def explain(key: str, request: Request):
    if HOSTED:
        raise HTTPException(403, "Local Ollama is available only in the local edition.")
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > 4096:
            raise HTTPException(413, "AI explanation request is too large.")
        raw.extend(chunk)
    try:
        data = json.loads(raw)
    except ValueError:
        raise HTTPException(400, "Invalid JSON.")
    if not isinstance(data, dict) or data.get("consent") is not True:
        raise HTTPException(400, "Explicit consent is required for local AI.")
    if not isinstance(data.get("module"), str) or not isinstance(data.get("model"), str):
        raise HTTPException(422, "Module and model are required.")
    mod = find_module(key, data["module"], request)
    try:
        return await asyncio.to_thread(local_explanation, mod["explanation"], data["model"])
    except ValueError as exc:
        raise HTTPException(400, str(exc))

@app.get("/api/analyses/{key}/report")
def report(key: str, request: Request, format: str = Query("json", pattern="^(json|html)$")):
    result = get_result(key, request)
    content = export_json(result) if format == "json" else export_html(result)
    media = "application/json" if format == "json" else "text/html"
    return Response(content, media_type=media,
                    headers={"Content-Disposition": f'attachment; filename="repolens-report.{format}"',
                             "X-Content-Type-Options": "nosniff"})

@app.delete("/api/analyses/{key}")
def delete(key: str, request: Request):
    get_result(key, request)
    del store[key]
    return {"deleted": True}

dist = ROOT / "frontend" / "dist"
if dist.is_dir():
    app.mount("/", StaticFiles(directory=dist, html=True), name="frontend")
