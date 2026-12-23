"""Orchestrate archive reading, parsing, resolution and graph analysis."""
from .archive_reader import read_repository, ArchiveError
from .ast_parser import parse_module
from .import_resolver import build_index, resolve_imports
from .call_resolver import resolve_calls
from .languages import language_for
from .js_parser import parse_js
from .web_parser import parse_html, parse_css, parse_config
from .web_resolver import resolve_web_imports, resolve_web_calls
from collections import Counter
from ..config import HOSTED
from .graph_engine import build_graph, impact
from ..services.explanations import explain_module

def analyze_repository(data, name="repository"):
    archive = read_repository(data)
    modules = []
    evidence_count = 0
    for path, source in archive["files"].items():
        language = language_for(path)
        if language == "Python":
            mod = parse_module(path, source)
            mod.update(language=language, parser_warnings=[])
        elif language in {"JavaScript", "TypeScript"}:
            mod = parse_js(path, source, language)
        elif language == "HTML":
            mod = parse_html(path, source)
        elif language == "CSS":
            mod = parse_css(path, source)
        else:
            mod = parse_config(path, source)
        evidence_count += sum(len(mod[k]) for k in ("functions", "imports", "calls", "classes"))
        if evidence_count > (12_000 if HOSTED else 40_000):
            raise ArchiveError("Repository contains too many syntax relationships to analyze safely.")
        modules.append(mod)
    python_modules = [m for m in modules if m["language"] == "Python"]
    web_modules = [m for m in modules if m["language"] != "Python"]
    index = build_index(python_modules)
    edges = resolve_imports(python_modules, index)
    # Web path lookup includes Python files but JavaScript call resolution never
    # crosses into Python. HTML/manifest paths may reference supported files.
    edges.extend(resolve_web_imports(web_modules, modules))
    resolve_calls(python_modules, index)
    resolve_web_calls(web_modules)
    graph, cycles = build_graph(modules, edges)
    for mod in modules:
        key = mod["id"]
        mod["dependencies"] = sorted(set(graph.successors(key)) - {key})
        mod["dependents"] = sorted(set(graph.predecessors(key)) - {key})
        mod["impact"] = impact(graph, key)
        mod["explanation"] = explain_module(mod)
        del mod["scopes"]
        mod.pop("exports", None)
        mod.pop("has_base", None)
    calls = [call for mod in modules for call in mod["calls"]]
    errors = [f"{m['path']}: {m['parse_error']}" for m in modules if m["parse_error"]]
    return {"schema_version": "1.1", "name": name, "modules": modules, "edges": edges,
            "cycles": cycles, "warnings": archive["warnings"] + errors + [f"{m['path']}: {w}" for m in modules for w in m["parser_warnings"]],
            "languages": dict(sorted(Counter(m["language"] for m in modules).items())),
            "stats": {"modules": len(modules), "dependencies": len(edges),
                      "functions": sum(len(m["functions"]) for m in modules),
                      "classes": sum(len(m["classes"]) for m in modules),
                      "lines": sum(m["lines"] for m in modules), "cycle_groups": len(cycles),
                      "calls": len(calls), "resolved_calls": sum(c["status"] == "resolved" for c in calls),
                      "unresolved_calls": sum(c["status"] == "unresolved" for c in calls),
                      "external_calls": sum(c["status"] == "external" for c in calls),
                      "parse_errors": len(errors), "skipped": archive["skipped"]}}
