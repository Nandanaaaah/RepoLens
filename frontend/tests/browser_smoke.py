"""Optional Playwright end-to-end check. Run from repository root."""
import io, os, subprocess, sys, time, tempfile, zipfile
from pathlib import Path
import httpx
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[2]
PORT=8765
server=subprocess.Popen([sys.executable,"-m","uvicorn","backend.app.main:app","--host","127.0.0.1","--port",str(PORT)],cwd=ROOT)
try:
    for _ in range(40):
        try:
            if httpx.get(f"http://127.0.0.1:{PORT}/api/health",timeout=.5,trust_env=False).is_success:break
        except httpx.HTTPError: pass
        time.sleep(.15)
    else: raise RuntimeError("Server did not start")
    with sync_playwright() as p:
        options={"headless":True,"args":["--no-sandbox","--disable-dev-shm-usage","--disable-gpu"]}
        if os.environ.get("CHROMIUM_EXECUTABLE"):
            options["executable_path"]=os.environ["CHROMIUM_EXECUTABLE"]
        browser=p.chromium.launch(**options)
        page=browser.new_page(viewport={"width":1440,"height":960},device_scale_factor=1,accept_downloads=True)
        errors=[]
        page.on("pageerror",lambda e:errors.append(str(e)))
        page.goto(f"http://127.0.0.1:{PORT}/")
        page.get_by_text("Local engine ready").wait_for()
        page.screenshot(path=ROOT/"docs/screenshots/01-landing.png",full_page=True)
        page.get_by_role("button",name="Try example").click()
        page.get_by_role("heading",name="Repository overview").wait_for(timeout=15000)
        page.locator(".react-flow__node").first.wait_for()
        page.wait_for_timeout(550)
        assert page.locator(".react-flow__node").count()==10
        assert page.locator(".react-flow__edge").count()==12
        page.get_by_label("Filter files by language").select_option("TypeScript")
        assert page.locator(".file").count()==2
        page.locator(".file").filter(has_text="messages.ts").click()
        page.get_by_role("heading",name="messages.ts",exact=True).wait_for()
        page.get_by_role("tab",name="Calls").click()
        assert page.get_by_text("trimName()",exact=True).is_visible()
        assert page.locator(".pill.resolved").count()==1
        page.get_by_label("Filter files by language").select_option("all")
        page.get_by_role("tab",name="Overview").click()
        page.locator(".file").filter(has_text="main.js").click()
        page.get_by_role("heading",name="main.js",exact=True).wait_for()
        page.screenshot(path=ROOT/"docs/screenshots/05-web-workspace.png")
        page.get_by_role("button",name="New analysis").click()
        page.get_by_role("button",name="Try Python sample").click()
        page.get_by_role("heading",name="Repository overview").wait_for(timeout=15000)
        page.locator(".react-flow__node").first.wait_for()
        page.wait_for_timeout(700)
        print("Demo nodes:",page.locator(".react-flow__node").count(), "edges:",page.locator(".react-flow__edge").count())
        assert page.locator(".react-flow__node").count()==10
        assert page.locator(".react-flow__edge").count()==11
        page.screenshot(path=ROOT/"docs/screenshots/02-workspace.png")
        page.get_by_label("Search files").fill("orders")
        assert page.locator(".file").count()==1
        page.locator(".file").first.click()
        page.get_by_role("heading",name="orders.py",exact=True).wait_for()
        page.get_by_label("Search files").fill("")
        page.get_by_role("tab",name="Source").click()
        assert "def checkout" in page.locator(".source-view").inner_text()
        page.get_by_role("tab",name="Calls").click()
        assert page.get_by_text("reserve()",exact=True).count()==1
        page.get_by_role("button",name="Impact",exact=True).click()
        assert page.get_by_text("Potentially affected modules").is_visible()
        page.wait_for_timeout(250)
        page.screenshot(path=ROOT/"docs/screenshots/03-impact.png")
        page.get_by_role("button",name="Cycles",exact=True).click()
        page.wait_for_timeout(300)
        assert page.locator(".react-flow__node").count()==2
        page.get_by_role("button",name="Circular dependency report").click()
        assert page.get_by_text("Group 1",exact=True).is_visible()
        page.get_by_role("button",name="Circular dependency report").click()
        page.get_by_role("button",name="Export",exact=False).click()
        with page.expect_download() as dl:
            page.get_by_role("link",name="Architecture JSON").click()
        assert dl.value.suggested_filename=="repolens-report.json"
        page.get_by_role("button",name="Export",exact=False).click()
        with page.expect_download() as dl:
            page.get_by_role("link",name="Offline HTML report").click()
        assert dl.value.suggested_filename=="repolens-report.html"
        page.get_by_role("button",name="New analysis").click()
        page.get_by_role("heading",name="See through your codebase.").wait_for()
        buffer=io.BytesIO()
        with zipfile.ZipFile(buffer,"w") as z:
            z.writestr("a.py","import b\nb.fn()\n")
            z.writestr("b.py","def fn(): pass\n")
        page.get_by_label("Repository ZIP").set_input_files({"name":"browser-test.zip","mimeType":"application/zip","buffer":buffer.getvalue()})
        page.get_by_role("heading",name="Repository overview").wait_for()
        page.locator(".react-flow__node").first.wait_for()
        assert page.locator(".react-flow__node").count()==2
        page.locator(".react-flow__node").filter(has_text="b.py").click()
        page.get_by_role("heading",name="b.py",exact=True).wait_for()
        assert not errors,errors
        print("PASS: web demo and language filter, Python regression graph, search, inspector, source, calls, impact, cycle report, JSON/HTML downloads, real Python ZIP upload and graph node selection.")
        page.get_by_role("button",name="New analysis").click()
        page.get_by_role("heading",name="See through your codebase.").wait_for()
        js_buffer=io.BytesIO()
        with zipfile.ZipFile(js_buffer,"w") as z:
            z.writestr("index.html",'<script type="module" src="a.js"></script>')
            z.writestr("a.js",'import {fn} from "./b.ts"; fn();')
            z.writestr("b.ts","export function fn(): void {}")
        page.get_by_label("Repository ZIP").set_input_files({"name":"mixed-browser-test.zip","mimeType":"application/zip","buffer":js_buffer.getvalue()})
        page.get_by_role("heading",name="Repository overview").wait_for()
        page.locator(".react-flow__node").first.wait_for()
        assert page.locator(".react-flow__node").count()==3
        assert page.locator(".react-flow__edge").count()==2
        page.locator(".file").filter(has_text="a.js").click()
        page.get_by_role("tab",name="Calls").click()
        assert page.locator(".pill.resolved").count()==1
        print("PASS: actual mixed-language ZIP upload and JS-to-TS call resolution.")
        page.get_by_role("button",name="New analysis").click()
        page.get_by_role("button",name="Choose folder").wait_for()
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root) / "ForestWatch-AI"
            (folder / "data").mkdir(parents=True)
            (folder / "venv").mkdir()
            (folder / "scripts").mkdir()
            (folder / "scripts" / "main.py").write_text("from scripts.helper import run\nrun()")
            (folder / "scripts" / "helper.py").write_text("def run(): pass")
            (folder / "venv" / "ignored.py").write_text("not analysed")
            (folder / ".env").write_text("SECRET=ignored")
            (folder / "oversized.py").write_bytes(b" " * (3 * 1024**2))
            # The whole folder exceeds the new ZIP cap, but the browser must
            # never read or upload the binary. A sparse fixture is cheap to create.
            with (folder / "data" / "satellite.tif").open("wb") as f:
                f.truncate(260 * 1024**2)
            with page.expect_response(lambda r: "/api/analyses?name=" in r.url) as response:
                page.get_by_label("Repository folder").set_input_files(str(folder))
            result = response.value.json()
            assert result["stats"]["modules"] == 2, result
            assert result["stats"]["skipped"] == 4, result
            assert sorted(m["path"] for m in result["modules"]) == ["scripts/helper.py","scripts/main.py"]
            assert response.value.request.sizes()["requestBodySize"] < 2048
            page.get_by_role("heading",name="Repository overview").wait_for()
            page.get_by_text("4 files skipped",exact=True).wait_for()
            print("PASS: 263+ MiB ForestWatch-style folder, source-only upload <2 KiB, four ignored files, paths preserved.")
        assert not errors,errors
        print("Browser JS errors:",errors)
        page.get_by_role("button",name="New analysis").click()
        page.set_viewport_size({"width":390,"height":844})
        page.screenshot(path=ROOT/"docs/screenshots/04-mobile.png",full_page=True)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"),"Mobile landing overflow"
        print("PASS: mobile landing width")
        browser.close()
finally:
    server.terminate()
    server.wait(timeout=10)
