"""Hosted frontend smoke check with local TLS. Requires openssl and Playwright."""
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import zipfile
import httpx
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
URL = "https://127.0.0.1:8766"
with tempfile.TemporaryDirectory() as temp:
    cert, key = Path(temp) / "cert.pem", Path(temp) / "key.pem"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                    "-keyout", str(key), "-out", str(cert), "-days", "1",
                    "-subj", "/CN=127.0.0.1"], check=True, capture_output=True)
    process = subprocess.Popen([sys.executable, "-m", "uvicorn", "backend.app.main:app",
                                "--host", "127.0.0.1", "--port", "8766",
                                "--ssl-keyfile", str(key), "--ssl-certfile", str(cert)],
                               cwd=ROOT, env={**os.environ, "REPOLENS_HOSTED": "1"})
    try:
        for _ in range(40):
            try:
                if httpx.get(URL + "/api/health", verify=False, timeout=.5, trust_env=False).is_success:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(.2)
        else:
            raise RuntimeError("Hosted server did not start")
        with sync_playwright() as p:
            options = {"headless": True, "args": ["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"]}
            if os.getenv("CHROMIUM_EXECUTABLE"):
                options["executable_path"] = os.environ["CHROMIUM_EXECUTABLE"]
            browser = p.chromium.launch(**options)
            context = browser.new_context(ignore_https_errors=True, viewport={"width": 1440, "height": 960}, accept_downloads=True)
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(URL)
            page.get_by_text("Online engine ready").wait_for()
            assert page.get_by_role("button", name="Choose folder").is_disabled()
            assert page.get_by_role("button", name="Choose ZIP").is_disabled()
            assert page.get_by_text("ZIP: up to 50 MiB", exact=False).is_visible()
            page.get_by_role("button", name="Try example").click()
            page.get_by_role("heading", name="Repository overview").wait_for(timeout=20000)
            assert page.get_by_text("Online analysis", exact=True).is_visible()
            assert page.get_by_text("Rank evidence with Ollama", exact=False).count() == 0
            page.get_by_role("button", name="New analysis").click()
            page.get_by_role("checkbox").check()
            assert page.get_by_role("button", name="Choose folder").is_enabled()
            folder = Path(temp) / "test-repository"
            folder.mkdir()
            (folder / "main.py").write_text("import helper\nhelper.run()")
            (folder / "helper.py").write_text("def run(): pass")
            with (folder / "ignored.tif").open("wb") as f:
                f.truncate(60 * 1024**2)
            with page.expect_response(lambda r: "/api/analyses?name=" in r.url) as analysis:
                page.get_by_label("Repository folder").set_input_files(str(folder))
            data = analysis.value.json()
            assert analysis.value.status == 200, data
            assert data["stats"]["modules"] == 2
            assert data["stats"]["skipped"] == 1
            assert data["stats"]["resolved_calls"] == 1
            page.get_by_role("heading", name="Repository overview").wait_for()
            page.get_by_role("button", name="Export", exact=False).click()
            with page.expect_download() as download:
                page.get_by_role("link", name="Architecture JSON").click()
            assert download.value.suggested_filename == "repolens-report.json"
            outsider = browser.new_context(ignore_https_errors=True)
            assert outsider.request.get(URL + "/api/analyses/" + data["id"]).status == 404
            assert not errors, errors
            print("PASS: online UI, consent, public demo, folder upload, resolved calls, report export, separate visitors, no JS errors.")
            browser.close()
    finally:
        process.terminate()
        process.wait(timeout=10)
