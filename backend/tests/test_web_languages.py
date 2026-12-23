"""Mixed-language parsing, static resolution, and security regression tests."""
import io
import zipfile
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from backend.app.analyzer.pipeline import analyze_repository
from backend.app.analyzer.archive_reader import read_repository, ArchiveError
from backend.app.main import app

def archive(files):
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w",zipfile.ZIP_DEFLATED) as z:
        for path,source in files.items():z.writestr(path,source)
    return buf.getvalue()

def modules(result):
    return {m["path"]:m for m in result["modules"]}

def test_mixed_repo():
    r=analyze_repository(archive({"main.py":"import helper","helper.py":"pass",
        "src/index.html":'<link rel="stylesheet" href="a.css"><script src="app.js"></script>',
        "src/a.css":"@import './base.css';","src/base.css":"body {color:red;}",
        "src/app.js":"import {f} from './f.ts'; f();","src/f.ts":"export function f(): number {return 1;}"}))
    assert r["languages"]=={"CSS":2,"HTML":1,"JavaScript":1,"Python":2,"TypeScript":1}
    m=modules(r)
    assert m["main.py"]["dependencies"]==["helper.py"]
    assert m["src/index.html"]["dependencies"]==["src/a.css","src/app.js"]
    assert m["src/a.css"]["dependencies"]==["src/base.css"]
    assert m["src/app.js"]["calls"][0]["status"]=="resolved"
    assert m["src/f.ts"]["impact"]["transitive"]==["src/index.html"]

@pytest.mark.parametrize("ext,language",[("js","JavaScript"),("jsx","JavaScript"),("mjs","JavaScript"),("cjs","JavaScript"),
                                         ("ts","TypeScript"),("tsx","TypeScript"),("mts","TypeScript"),("cts","TypeScript")])
def test_supported_js_variants(ext,language):
    src="export function f(x) { return x; }"
    r=analyze_repository(archive({"app."+ext:src}))
    assert r["modules"][0]["language"]==language
    assert r["modules"][0]["functions"][0]["name"]=="f"

def test_es_named_default_namespace_alias():
    r=analyze_repository(archive({"app.js":"""import d, {hello as h} from './lib.js';
import * as ns from './lib.js';
d(); h(); ns.hello();""",
        "lib.js":"export default function main() {}\nexport function hello() {}"}))
    calls=modules(r)["app.js"]["calls"]
    assert [c["status"] for c in calls]==["resolved"]*3
    assert "main@" in calls[0]["target"]
    assert "hello@" in calls[1]["target"]

def test_tsx_and_arrow_functions():
    r=analyze_repository(archive({"app.tsx":"""import { greet } from './greet.ts';
export function App(){ return <div>{greet('you')}</div>; }""",
        "greet.ts":"export const greet = (name: string): string => name;"}))
    m=modules(r)
    assert m["app.tsx"]["calls"][0]["status"]=="resolved"
    assert m["greet.ts"]["functions"][0]["parameters"]==["name"]

def test_type_only_import_not_function_binding():
    r=analyze_repository(archive({"app.ts":"import type {f} from './lib'; f();","lib.ts":"export function f() {}"}))
    m=modules(r)["app.ts"]
    assert m["imports"][0]["kind"]=="TypeScript type import"
    assert m["calls"][0]["status"]=="unresolved"

def test_shadowed_binding_and_assignment():
    r=analyze_repository(archive({"app.js":"""import {f} from './lib.js';
function compute(f) { f(); }
f = console.log; f();""","lib.js":"export function f() {}"}))
    assert all(c["status"]=="unresolved" for c in modules(r)["app.js"]["calls"])

def test_commonjs_named_export():
    r=analyze_repository(archive({"app.cjs":"const lib = require('./lib.cjs'); const {f: g} = require('./lib.cjs'); lib.f(); g();",
        "lib.cjs":"function f() {}\nmodule.exports = {f};"}))
    m=modules(r)["app.cjs"]
    assert m["dependencies"]==["lib.cjs"]
    assert [c["status"] for c in m["calls"][-2:]]==["resolved","resolved"]

def test_commonjs_reassigned_exports_uncertain():
    r=analyze_repository(archive({"app.cjs":"const lib=require('./lib.cjs'); lib.f();",
        "lib.cjs":"function f(){} function g(){} module.exports={f}; module.exports={g};"}))
    assert modules(r)["app.cjs"]["calls"][-1]["status"]=="unresolved"

def test_shadowed_require_not_dependency():
    r=analyze_repository(archive({"a.js":"function RequireTest(require) { require('./b.js'); }",
        "b.js":"export function f() {}"}))
    assert modules(r)["a.js"]["imports"][0]["status"]=="unresolved"
    assert not r["edges"]

def test_dynamic_import_and_bare_reference():
    r=analyze_repository(archive({"a.js":"import('./b.js'); import(name); import 'react'; import '@/alias';",
        "b.js":"export function f() {}"}))
    m=modules(r)["a.js"]
    assert [i["status"] for i in m["imports"]]==["internal","unresolved","external","unresolved"]

def test_ambiguous_extension():
    r=analyze_repository(archive({"a.js":"import {f} from './lib'; f();","lib.js":"export function f() {}",
        "lib.ts":"export function f() {}"}))
    assert modules(r)["a.js"]["imports"][0]["status"]=="unresolved"

def test_js_circular_and_impact():
    r=analyze_repository(archive({"a.js":"import './b.js';","b.js":"import './c.js';","c.js":"import './b.js';"}))
    assert r["cycles"]==[["b.js","c.js"]]
    assert modules(r)["b.js"]["impact"]["total"]==2

def test_html_external_and_comments():
    r=analyze_repository(archive({"index.html":"<!-- <script src='fake.js'></script> -->\n<script src='main.js?v=1'></script><script src='https://example.test/a.js'></script>",
        "main.js":"pass;","fake.js":"pass;"}))
    m=modules(r)["index.html"]
    assert m["dependencies"]==["main.js"]
    assert [i["status"] for i in m["imports"]]==["internal","external"]

def test_html_base_uncertain():
    r=analyze_repository(archive({"index.html":"<base href='https://external.test/'><script src='main.js'></script>","main.js":"pass;"}))
    assert modules(r)["index.html"]["imports"][0]["status"]=="unresolved"

def test_css_import_comments():
    r=analyze_repository(archive({"style.css":"/* @import 'fake.css'; */\n@import url('./base.css');\n@import 'https://example.test/a.css';",
        "base.css":"body {color:red;}","fake.css":"body {color:blue;}"}))
    m=modules(r)["style.css"]
    assert m["dependencies"]==["base.css"]
    assert m["imports"][0]["line"]==2
    assert m["imports"][1]["status"]=="external"

def test_manifest_and_package_json():
    r=analyze_repository(archive({"manifest.json":'{"background":{"service_worker":"background.js"},"action":{"default_popup":"popup.html"},"content_scripts":[{"js":["background.js"]}]}',
        "background.js":"function f() {}","popup.html":"<p>Example</p>",
        "package.json":'{"main":"background.js","dependencies":{"react":"19"}}',
        "secrets.json":"{\"secret\": \"ignored\"}"}))
    m=modules(r)
    assert m["manifest.json"]["dependencies"]==["background.js","popup.html"]
    assert m["manifest.json"]["imports"][0]["line"] is None
    assert m["package.json"]["dependencies"]==["background.js"]
    assert m["package.json"]["imports"][-1]["status"]=="external"
    assert "secrets.json" not in m

def test_web_outside_root_not_mapped():
    r=analyze_repository(archive({"index.html":"<script src='../outside.js'></script>","outside.js":"pass;"}))
    assert not r["edges"]

def test_ignored_built_assets():
    r=read_repository(archive({"app.js":"pass;","node_modules/dep/index.js":"pass;","dist/bundle.js":"pass;","generated.min.js":"pass;","credentials.js":"bad","data.json":"{}"}))
    assert set(r["files"])=={"app.js"}

def test_no_runtime_execution(tmp_path):
    marker=tmp_path/"not-created"
    r=analyze_repository(archive({"a.js":f"require('fs').writeFileSync({str(marker)!r}, 'test'); throw new Error('never run');"}))
    assert r["stats"]["modules"]==1
    assert not marker.exists()

def test_malformed_js_warning():
    r=analyze_repository(archive({"a.js":"const broken = ;","b.js":"function valid() {}"}))
    assert modules(r)["a.js"]["parser_warnings"]
    assert r["warnings"]

def test_web_demo_and_reports():
    with TestClient(app) as c:
        res=c.post("/api/demo?example=web")
        assert res.status_code==200
        data=res.json()
        assert data["stats"]["modules"]==10 and data["stats"]["dependencies"]==12
        assert data["stats"]["resolved_calls"]==6
        assert data["languages"]["JavaScript"]==4
        report=c.get(f"/api/analyses/{data['id']}/report?format=html")
        assert report.status_code==200 and "JavaScript" in report.text and "Static references" in report.text
        assert c.post("/api/demo?example=invalid").status_code==422
