import io
import json
import stat
import zipfile
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from backend.app.analyzer.archive_reader import read_repository, ArchiveError
from backend.app.analyzer.pipeline import analyze_repository
from backend.app.config import LIMITS
from backend.app.main import app
from backend.app.services.report_generator import export_html, export_json
from backend.app.services.ollama_client import local_explanation

def archive(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for path, source in files.items():
            z.writestr(path, source)
    return buf.getvalue()

def mods(result):
    return {m["path"]: m for m in result["modules"]}

def test_safe_read():
    result=read_repository(archive({"repo/a.py":"x=1","repo/b.py":"x=2","repo/README.md":"ignore"}))
    assert set(result["files"])=={"a.py","b.py"}
    assert result["skipped"]==1

@pytest.mark.parametrize("path",["../escape.py","/escape.py","C:/escape.py","foo/../../escape.py","foo\\escape.py","foo//bad.py","foo/./bad.py","CON.py","foo./bad.py"])
def test_unsafe_path(path):
    with pytest.raises(ArchiveError):read_repository(archive({path:"pass"}))

@pytest.mark.parametrize("data",[b"not zip",b"",archive({"README.md":"no python"})])
def test_invalid_archive(data):
    with pytest.raises(ArchiveError):read_repository(data)

def test_ignored():
    result=read_repository(archive({"app.py":"pass",".env.py":"secret","venv/lib.py":"pass",".git/a.py":"pass","credentials.py":"secret","node_modules/a.py":"pass","data.bin":b"abc"}))
    assert set(result["files"])=={"app.py"}
    assert result["skipped"]==6

def test_duplicate_case():
    with pytest.raises(ArchiveError):read_repository(archive({"a.py":"pass","A.py":"pass"}))

def test_symlink():
    b=io.BytesIO()
    with zipfile.ZipFile(b,"w") as z:
        info=zipfile.ZipInfo("link.py")
        info.create_system=3
        info.external_attr=(stat.S_IFLNK|0o777)<<16
        z.writestr(info,"/etc/passwd")
    with pytest.raises(ArchiveError):read_repository(b.getvalue())

@pytest.mark.parametrize("limit",["archive_bytes","expanded_bytes","entries","python_files","source_bytes"])
def test_archive_limits(limit):
    with pytest.raises(ArchiveError):
        read_repository(archive({"a.py":"x=1","b.py":"x=2"}),replace(LIMITS,**{limit:1}))

def test_oversized_file_skipped():
    r=read_repository(archive({"a.py":"x=1","b.py":"x="+"1"*30}),replace(LIMITS,file_bytes=10))
    assert list(r["files"])==["a.py"] and r["warnings"]

def test_ast_metadata():
    r=analyze_repository(archive({"app.py":'"""Module docs."""\nclass Thing:\n    """Class docs."""\n    async def run(self, value):\n        return value\n'}))
    m=r["modules"][0]
    assert m["docstring"]=="Module docs." and m["classes"][0]["name"]=="Thing"
    f=m["functions"][0]
    assert f["qualified_name"]=="Thing.run" and f["line"]==4 and f["end_line"]==5
    assert f["async"] is True and f["parameters"]==["self","value"]

def test_never_execute(tmp_path):
    target=tmp_path/"should_not_exist"
    r=analyze_repository(archive({"app.py":f"from pathlib import Path\nPath({str(target)!r}).write_text('oops')"}))
    assert r["stats"]["modules"]==1
    assert not target.exists()

def test_resolution_alias_relative_src():
    r=analyze_repository(archive({"repo/src/pkg/__init__.py":"","repo/src/pkg/a.py":"from .b import work as run\nimport json\nimport requests\ndef task():\n    run()\n","repo/src/pkg/b.py":"def work():\n    return 1"}))
    m=mods(r)["src/pkg/a.py"]
    assert m["dependencies"]==["src/pkg/b.py"]
    assert [i["status"] for i in m["imports"]]==["internal","stdlib","external"]
    assert m["calls"][0]["target"]=="src/pkg/b.py::work@1"

def test_unresolved_relative_and_dynamic():
    r=analyze_repository(archive({"pkg/__init__.py":"","pkg/a.py":"from .missing import x\ndef f(x):\n    x()\n    getattr(x,'method')()"}))
    m=mods(r)["pkg/a.py"]
    assert m["imports"][0]["status"]=="unresolved"
    assert all(c["status"]=="unresolved" for c in m["calls"])

def test_shadowing_and_ambiguous_bindings():
    r=analyze_repository(archive({"a.py":"from b import run\ndef f(run):\n    run()\nrun = print\nrun()\n","b.py":"def run(): pass"}))
    assert all(c["status"]=="unresolved" for c in mods(r)["a.py"]["calls"])

def test_module_attribute_binding():
    r=analyze_repository(archive({"a.py":"import b as alias\nalias.run()","b.py":"def run(): pass"}))
    assert mods(r)["a.py"]["calls"][0]["target"]=="b.py::run@1"

def test_source_syntax_error_reported():
    r=analyze_repository(archive({"good.py":"x=1","bad.py":"def ("}))
    assert r["stats"]["parse_errors"]==1 and r["warnings"]

def test_graph_impact_cycle():
    r=analyze_repository(archive({"a.py":"import b","b.py":"import c","c.py":"import b","d.py":"import a","e.py":"pass"}))
    assert r["cycles"]==[["b.py","c.py"]]
    impact=mods(r)["b.py"]["impact"]
    assert impact=={"direct":["a.py","c.py"],"transitive":["d.py"],"total":3}
    assert mods(r)["e.py"]["impact"]["total"]==0

def test_self_cycle():
    r=analyze_repository(archive({"a.py":"import a"}))
    assert r["cycles"]==[["a.py"]] and mods(r)["a.py"]["impact"]["total"]==0

def test_no_fake_edges_for_external():
    r=analyze_repository(archive({"a.py":"import math\nimport requests"}))
    assert r["edges"]==[]

def test_html_escapes_source_and_names():
    r=analyze_repository(archive({"<script>.py":"def f(): pass"})," <script>alert(1)</script>")
    html=export_html(r)
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert "source" not in json.loads(export_json(r))["modules"][0]

def test_api_workflow():
    with TestClient(app) as c:
        assert c.get("/api/health").json()["status"]=="ok"
        r=c.post("/api/analyses?name=example.zip",content=archive({"a.py":"import b","b.py":"pass"}),headers={"Content-Type":"application/zip"})
        assert r.status_code==200
        d=r.json();key=d["id"]
        assert d["stats"]["dependencies"]==1
        assert c.get(f"/api/analyses/{key}/modules/b.py").json()["path"]=="b.py"
        assert c.get(f"/api/analyses/{key}/impact/b.py").json()["direct"]==["a.py"]
        for format in ["json","html"]:
            report=c.get(f"/api/analyses/{key}/report?format={format}")
            assert report.status_code==200 and "attachment" in report.headers["content-disposition"]
        assert c.delete(f"/api/analyses/{key}").status_code==200
        assert c.get(f"/api/analyses/{key}").status_code==404

def test_api_errors():
    with TestClient(app) as c:
        assert c.post("/api/analyses",content=b"invalid",headers={"Content-Type":"application/zip"}).status_code==422
        assert c.post("/api/analyses",content=b"invalid").status_code==415
        assert c.post("/api/analyses",content=b"x",headers={"Content-Type":"application/zip","Content-Length":str(LIMITS.archive_bytes+1)}).status_code==413

def test_demo():
    with TestClient(app) as c:
        r=c.post("/api/demo")
        assert r.status_code==200
        assert r.json()["stats"]["cycle_groups"]==1

def test_ollama_fallback(monkeypatch):
    import httpx
    def fail(*args,**kwargs):
        raise httpx.ConnectError("not installed")
    monkeypatch.setattr(httpx.Client,"get",fail)
    facts=[{"id":"f1","text":"One module.","lines":[]}]
    assert local_explanation(facts,"llama3.2")["facts"]==facts
    with pytest.raises(ValueError):local_explanation(facts,"example-cloud")

def test_local_ai_consent():
    with TestClient(app) as c:
        key=c.post("/api/demo").json()["id"]
        assert c.post(f"/api/analyses/{key}/explain",json={"module":"shop/main.py","model":"llama3.2"}).status_code==400

def test_large_ignored_data_is_not_decompressed(tmp_path, monkeypatch):
    path = tmp_path / "satellite-repo.zip"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("ForestWatch/scripts/main.py", "print('static only')")
        z.writestr("ForestWatch/data/satellite.tif", b"0" * (101 * 1024**2))
        z.writestr("ForestWatch/venv/lib.py", "ignored")
    original_open = zipfile.ZipFile.open
    def source_only(self, member, *args, **kwargs):
        name = member.filename if isinstance(member, zipfile.ZipInfo) else member
        assert name.endswith("scripts/main.py"), f"Unexpected decompression: {name}"
        return original_open(self, member, *args, **kwargs)
    monkeypatch.setattr(zipfile.ZipFile, "open", source_only)
    result = read_repository(path)
    assert result["files"] == {"scripts/main.py": "print('static only')"}
    assert result["skipped"] == 2


def test_real_zip_above_old_upload_limit(tmp_path):
    path = tmp_path / "larger-than-20mib.zip"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as z:
        z.writestr("main.py", "import helper\nhelper.run()")
        z.writestr("helper.py", "def run(): pass")
        z.writestr("data/imagery.tif", b"\0" * (25 * 1024**2))
    assert path.stat().st_size > 20 * 1024**2
    with TestClient(app) as client, path.open("rb") as body:
        response = client.post("/api/analyses?name=forest.zip", content=body.read(),
                               headers={"Content-Type": "application/zip"})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["stats"]["modules"] == 2
    assert result["stats"]["skipped"] == 1
    assert result["stats"]["resolved_calls"] == 1


def test_zip_limit_explains_folder_alternative():
    with TestClient(app) as client:
        response = client.post("/api/analyses", content=b"test", headers={
            "Content-Type": "application/zip", "Content-Length": str(LIMITS.archive_bytes+1)})
    assert response.status_code == 413
    assert "project folder" in response.json()["detail"]


def test_folder_prefilter_counts_are_reported():
    with TestClient(app) as client:
        response = client.post("/api/analyses?name=forest.zip&prefiltered=42&oversized=1",
                               content=archive({"repository/main.py": "pass"}),
                               headers={"Content-Type": "application/zip"})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["stats"]["skipped"] == 42
    assert "42 files" in result["warnings"][0]
    assert "1 supported source" in result["warnings"][1]
