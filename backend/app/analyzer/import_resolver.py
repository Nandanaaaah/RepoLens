"""Resolve syntactic import statements against an index of uploaded paths."""
from collections import defaultdict
from pathlib import PurePosixPath
import sys

def module_name(path: str) -> str:
    parts = list(PurePosixPath(path).parts)
    if parts[0] == "src" and len(parts) > 1:
        parts.pop(0)
    if parts[-1] == "__init__.py":
        parts.pop()
    else:
        parts[-1] = parts[-1][:-3]
    return ".".join(parts)

def build_index(modules):
    index = defaultdict(list)
    for mod in modules:
        mod["module_name"] = module_name(mod["path"])
        index[mod["module_name"]].append(mod["id"])
    return dict(index)

def absolute_base(mod, imp):
    if not imp["from"]:
        return imp["name"]
    if not imp["level"]:
        return imp["module"] or ""
    package = mod["module_name"].split(".") if mod["module_name"] else []
    if not mod["path"].endswith("__init__.py"):
        package = package[:-1]
    level = imp["level"]
    if not package or level > len(package):
        return None
    prefix = package[:len(package)-level+1]
    if imp["module"]:
        prefix += imp["module"].split(".")
    return ".".join(prefix)

def resolve_imports(modules, index):
    edges = {}
    roots = {name.split(".")[0] for name in index if name}
    for mod in modules:
        for imp in mod["imports"]:
            base = absolute_base(mod, imp)
            full = f"{base}.{imp['name']}" if imp["from"] and base else base
            imp["absolute"] = base
            targets = []
            status = "unresolved"
            # A from-import can refer to a module or a symbol in a package.
            # Only record the submodule if a same-name package binding is absent.
            candidates = [base]
            if imp["from"] and full in index:
                base_mods = index.get(base, [])
                base_record = next((m for m in modules if m["id"] in base_mods), None)
                bindings = (base_record or {}).get("scopes", {}).get("<module>", {}).get("bindings", {})
                if imp["name"] not in bindings:
                    candidates.append(full)
            if base and any(len(index.get(c, [])) > 1 for c in candidates):
                status = "unresolved"
            elif base:
                targets = sorted({index[c][0] for c in candidates if c in index and len(index[c]) == 1})
                if targets:
                    status = "internal"
                elif imp["level"] or base.split(".")[0] in roots:
                    status = "unresolved"
                elif base.split(".")[0] in sys.stdlib_module_names:
                    status = "stdlib"
                else:
                    status = "external"
            imp.update(status=status, targets=targets)
            for target in targets:
                # "from . import foo" inside __init__ isn't a self-import.
                if target == mod["id"] and imp["from"] and imp["level"] and not imp["module"]:
                    continue
                k = (mod["id"], target)
                edge = edges.setdefault(k, {"source": k[0], "target": k[1], "lines": []})
                edge["lines"].append(imp["line"])
    for edge in edges.values():
        edge["lines"] = sorted(set(edge["lines"]))
    return sorted(edges.values(), key=lambda e: (e["source"], e["target"]))
