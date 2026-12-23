"""Orchestrate archive reading, parsing, resolution and graph analysis."""
from .archive_reader import read_repository, ArchiveError
from .ast_parser import parse_module
from .import_resolver import build_index, resolve_imports
from .call_resolver import resolve_calls
from .graph_engine import build_graph, impact
from ..services.explanations import explain_module

def analyze_repository(data, name="repository"):
    archive = read_repository(data)
    modules = []
    evidence_count = 0
    for path, source in archive["files"].items():
        mod = parse_module(path, source)
        evidence_count += sum(len(mod[k]) for k in ("functions", "imports", "calls", "classes"))
        if evidence_count > 40_000:
            raise ArchiveError("Repository contains too many syntax relationships to analyze safely.")
        modules.append(mod)
    index = build_index(modules)
    edges = resolve_imports(modules, index)
    resolve_calls(modules, index)
    graph, cycles = build_graph(modules, edges)
    for mod in modules:
        key = mod["id"]
        mod["dependencies"] = sorted(set(graph.successors(key)) - {key})
        mod["dependents"] = sorted(set(graph.predecessors(key)) - {key})
        mod["impact"] = impact(graph, key)
        mod["explanation"] = explain_module(mod)
        del mod["scopes"]
    calls = [call for mod in modules for call in mod["calls"]]
    errors = [f"{m['path']}: {m['parse_error']}" for m in modules if m["parse_error"]]
    return {"schema_version": "1.0", "name": name, "modules": modules, "edges": edges,
            "cycles": cycles, "warnings": archive["warnings"] + errors,
            "stats": {"modules": len(modules), "dependencies": len(edges),
                      "functions": sum(len(m["functions"]) for m in modules),
                      "classes": sum(len(m["classes"]) for m in modules),
                      "lines": sum(m["lines"] for m in modules), "cycle_groups": len(cycles),
                      "calls": len(calls), "resolved_calls": sum(c["status"] == "resolved" for c in calls),
                      "unresolved_calls": sum(c["status"] == "unresolved" for c in calls),
                      "external_calls": sum(c["status"] == "external" for c in calls),
                      "parse_errors": len(errors), "skipped": archive["skipped"]}}
