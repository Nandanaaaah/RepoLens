"""Supported source formats and safe per-file dispatch."""
from pathlib import PurePosixPath

LANGUAGES = {
    ".py": "Python", ".js": "JavaScript", ".mjs": "JavaScript", ".cjs": "JavaScript",
    ".jsx": "JavaScript", ".ts": "TypeScript", ".mts": "TypeScript", ".cts": "TypeScript",
    ".tsx": "TypeScript", ".html": "HTML", ".htm": "HTML", ".css": "CSS",
}
JS_SUFFIXES = (".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".mts", ".cts")
CONFIG_NAMES = {"manifest.json", "package.json"}

def language_for(path):
    p = PurePosixPath(path)
    name = p.name.lower()
    if name in CONFIG_NAMES:
        return "JSON"
    if name.endswith((".min.js", ".min.css")):
        return None
    return LANGUAGES.get(p.suffix.lower())

def empty_module(path, source, language):
    return {"id": path, "path": path, "source": source, "language": language,
            "lines": len(source.splitlines()), "docstring": "", "functions": [], "classes": [],
            "imports": [], "calls": [], "scopes": {}, "parse_error": None,
            "module_name": path, "exports": {}, "parser_warnings": []}

def reference(name, line, kind, **extra):
    return {"name": name, "line": line, "kind": kind, "alias": None,
            "module": None, "level": 0, "from": False, "scope": "<module>",
            "conditional": False, "status": "unresolved", "targets": [], **extra}
