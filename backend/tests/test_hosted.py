"""Public mode regression tests. Run with REPOLENS_HOSTED=1."""
import io
import zipfile

import pytest
from fastapi.testclient import TestClient
from backend.app import main
from backend.app.config import HOSTED, HOSTED_LIMITS

pytestmark = pytest.mark.skipif(not HOSTED, reason="Requires REPOLENS_HOSTED=1")

@pytest.fixture(autouse=True)
def reset_state():
    main.store.clear()
    main.recent_sessions.clear()
    main.recent_analyses.clear()
    yield
    main.store.clear()

def client():
    return TestClient(main.app, base_url="https://testserver")

def zip_source():
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        z.writestr("main.py", "import util\nutil.run()")
        z.writestr("util.py", "def run(): pass")
    return data.getvalue()

def test_hosted_config_and_health():
    with client() as c:
        r = c.get("/api/health")
        assert r.status_code == 200
        assert r.json()["mode"] == "hosted"
        assert r.json()["limits"]["archive_bytes"] == HOSTED_LIMITS.archive_bytes
        assert r.json()["ttl_seconds"] == 600
        assert "HttpOnly" in r.headers["set-cookie"]
        assert "Secure" in r.headers["set-cookie"]
        assert "SameSite=strict" in r.headers["set-cookie"]

def test_hosted_upload_requires_consent_and_isolated_results():
    with client() as a, client() as b:
        headers = {"content-type": "application/zip"}
        denied = a.post("/api/analyses", content=zip_source(), headers=headers)
        assert denied.status_code == 400
        r = a.post("/api/analyses?consent=true&name=demo.zip", content=zip_source(), headers=headers)
        assert r.status_code == 200, r.text
        result = r.json()
        assert result["stats"]["resolved_calls"] == 1
        key = result["id"]
        assert a.get(f"/api/analyses/{key}").status_code == 200
        assert a.get(f"/api/analyses/{key}/report?format=html").status_code == 200
        assert b.get(f"/api/analyses/{key}").status_code == 404
        assert b.get(f"/api/analyses/{key}/modules/main.py").status_code == 404
        assert b.get(f"/api/analyses/{key}/report").status_code == 404
        assert b.delete(f"/api/analyses/{key}").status_code == 404
        assert a.delete(f"/api/analyses/{key}").status_code == 200
        assert a.get(f"/api/analyses/{key}").status_code == 404

def test_hosted_demo_and_local_ai_disabled():
    with client() as c:
        r = c.post("/api/demo?example=web")
        assert r.status_code == 200, r.text
        assert r.json()["stats"]["modules"] == 10
        key = r.json()["id"]
        assert c.post(f"/api/analyses/{key}/explain", json={"consent": True}).status_code == 403

def test_hosted_cross_site_and_size_checks():
    with client() as c:
        assert c.post("/api/demo", headers={"origin": "https://external.example"}).status_code == 403
        assert c.post("/api/demo", headers={"sec-fetch-site": "cross-site"}).status_code == 403
        assert c.post("/api/analyses?consent=true", content=b"x", headers={
            "content-type": "application/zip",
            "content-length": str(HOSTED_LIMITS.archive_bytes+1)}).status_code == 413

def test_hosted_rate_limit_and_replacement():
    with client() as c:
        old = None
        for _ in range(4):
            r = c.post("/api/demo")
            assert r.status_code == 200, r.text
            if old:
                assert c.get(f"/api/analyses/{old}").status_code == 404
            old = r.json()["id"]
        assert c.post("/api/demo").status_code == 429
