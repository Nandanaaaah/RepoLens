"""Local FastAPI app. Raw ZIP streaming avoids multipart temporary extraction."""
import asyncio
from collections import OrderedDict
from contextlib import asynccontextmanager
import io
import json
from pathlib import Path
import subprocess
import sys
import time
import tempfile
import uuid
import zipfile

from fastapi import FastAPI, HTTPException, Request, Query
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .config import LIMITS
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

app = FastAPI(title="RepoLens", version="0.3.0", lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver", "[::1]"])
store = OrderedDict()
analysis_lock = asyncio.Lock()
TTL = 3600
MAX_RESULTS = 3

@app.middleware("http")
async def privacy_headers(request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
    return response

def cleanup():
    now = time.monotonic()
    for key in list(store):
        if now - store[key][0] > TTL:
            del store[key]
    while len(store) > MAX_RESULTS:
        store.popitem(last=False)

def get_result(key):
    cleanup()
    if key not in store:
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
        raise HTTPException(408, "Analysis exceeded the 60 second timeout.")
    except (ValueError, OSError):
        raise HTTPException(422, "Could not read the analysis worker result.")
    if "error" in payload:
        raise HTTPException(422, payload["error"])
    return payload["result"]

async def analyze(data, name, prefiltered=0, oversized=0):
    if analysis_lock.locked():
        raise HTTPException(429, "Another analysis is running. Please try again shortly.")
    async with analysis_lock:
        result = await asyncio.to_thread(execute_worker, data, name[:120])
        if prefiltered:
            result["stats"]["skipped"] += prefiltered
            result["warnings"].append(f"Folder selection skipped {prefiltered:,} files before upload (unsupported, ignored or oversized).")
        if oversized:
            result["warnings"].append(f"{oversized:,} supported source files exceeded the per-file size limit and were omitted.")
        key = uuid.uuid4().hex
        result["id"] = key
        store[key] = (time.monotonic(), result)
        cleanup()
        return result

@app.get("/api/health")
def health():
    return {"status": "ok", "version": "0.3.0", "mode": "local"}

@app.post("/api/analyses")
async def upload(request: Request, name: str = Query("repository.zip", max_length=120),
                 prefiltered: int = Query(0, ge=0, le=1_000_000),
                 oversized: int = Query(0, ge=0, le=1_000_000)):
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
    if analysis_lock.locked():
        raise HTTPException(429, "Another analysis is running. Please try again shortly.")
    with tempfile.TemporaryDirectory(prefix="repolens-") as directory:
        path = Path(directory) / "repository.zip"
        total = 0
        with path.open("wb") as output:
            async for chunk in request.stream():
                total += len(chunk)
                if total > LIMITS.archive_bytes:
                    raise HTTPException(413, too_large)
                output.write(chunk)
        return await analyze(path, name.removesuffix(".zip"), prefiltered, oversized)

@app.post("/api/demo")
async def demo(example: str = Query("shop", pattern="^(shop|web)$")):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        root = ROOT / "examples" / example
        for path in sorted(root.rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                archive.write(path, path.relative_to(root))
    return await analyze(buffer.getvalue(), "sample-" + example)

@app.get("/api/analyses/{key}")
def result(key: str):
    return get_result(key)

@app.get("/api/analyses/{key}/modules/{module_id:path}")
def module(key: str, module_id: str):
    return find_module(key, module_id)

def find_module(key, module_id):
    for mod in get_result(key)["modules"]:
        if mod["id"] == module_id:
            return mod
    raise HTTPException(404, "Module not found.")

@app.get("/api/analyses/{key}/impact/{module_id:path}")
def module_impact(key: str, module_id: str):
    return find_module(key, module_id)["impact"]

@app.post("/api/analyses/{key}/explain")
async def explain(key: str, request: Request):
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
    mod = find_module(key, data["module"])
    try:
        return await asyncio.to_thread(local_explanation, mod["explanation"], data["model"])
    except ValueError as exc:
        raise HTTPException(400, str(exc))

@app.get("/api/analyses/{key}/report")
def report(key: str, format: str = Query("json", pattern="^(json|html)$")):
    result = get_result(key)
    content = export_json(result) if format == "json" else export_html(result)
    media = "application/json" if format == "json" else "text/html"
    return Response(content, media_type=media,
                    headers={"Content-Disposition": f'attachment; filename="repolens-report.{format}"',
                             "X-Content-Type-Options": "nosniff"})

@app.delete("/api/analyses/{key}")
def delete(key: str):
    get_result(key)
    del store[key]
    return {"deleted": True}

dist = ROOT / "frontend" / "dist"
if dist.is_dir():
    app.mount("/", StaticFiles(directory=dist, html=True), name="frontend")
