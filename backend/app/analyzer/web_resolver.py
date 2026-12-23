"""Path and explicit export resolution for web-language modules."""
import posixpath
from urllib.parse import urlsplit, unquote
from pathlib import PurePosixPath
from .languages import JS_SUFFIXES
from .call_resolver import binding

def local_path(spec, source, web_path):
    """Return a normalized repo-relative path or status, no filesystem access."""
    if not spec or any(c in spec for c in ("\\","\x00")):
        return None,"unresolved"
    try:
        parsed=urlsplit(spec)
    except ValueError:
        return None,"unresolved"
    if parsed.scheme or parsed.netloc or spec.startswith("//"):
        return None,"external"
    # JS bare specifiers are package/alias candidates, not repository paths.
    if not web_path and not spec.startswith(("./","../","/")):
        return None,"unresolved" if spec.startswith(("@/","~/","#")) else "external"
    # Only literal path lookup, no URL/network requests.
    raw=unquote(parsed.path)
    if not raw or "\\" in raw or "\x00" in raw:
        return None,"unresolved"
    if not web_path and raw.startswith("/"):
        # Bundlers may use project-root URLs; exact archive path is evidence only.
        path=posixpath.normpath(raw.lstrip("/"))
    elif raw.startswith("/"):
        path=posixpath.normpath(raw.lstrip("/"))
    else:
        path=posixpath.normpath(posixpath.join(posixpath.dirname(source),raw))
    if path in {".",".."} or path.startswith("../") or path.startswith("/"):
        return None,"unresolved"
    return path,"unresolved"

def resolve_web_imports(modules, all_modules=None):
    by_id={m["id"]:m for m in (all_modules if all_modules is not None else modules)}
    edges={}
    for mod in modules:
        for imp in mod["imports"]:
            spec=imp["name"]
            if imp.get("dynamic"):
                target,status=None,"unresolved"
            else:
                target,status=local_path(spec,mod["path"],imp.get("web_path",False))
            candidates=[]
            if target:
                if target in by_id:
                    candidates=[target]
                elif mod["language"] in {"JavaScript","TypeScript"} or imp["kind"] in {"Package entry","Package export"}:
                    # Avoid guessing when multiple valid extension candidates exist.
                    if not PurePosixPath(target).suffix:
                        candidates=[target+ext for ext in JS_SUFFIXES if target+ext in by_id]
                        candidates.extend(target+"/index"+ext for ext in JS_SUFFIXES if target+"/index"+ext in by_id)
                    elif PurePosixPath(target).suffix in {".js",".mjs",".cjs"}:
                        # TS projects often refer to emitted JS paths; don't infer those
                        # without config or runtime evidence.
                        candidates=[]
            if len(candidates)==1:
                status="internal"
            else:
                candidates=[]
            imp.update(status=status,targets=candidates)
            for target in candidates:
                edge=edges.setdefault((mod["id"],target),{"source":mod["id"],"target":target,"lines":[],"kinds":[]})
                if imp["line"] is not None:
                    edge["lines"].append(imp["line"])
                edge["kinds"].append(imp["kind"])
    for e in edges.values():
        e["lines"]=sorted(set(e["lines"]))
        e["kinds"]=sorted(set(e["kinds"]))
    return list(edges.values())

def resolve_web_calls(modules):
    by_id={m["id"]:m for m in modules}
    for mod in modules:
        for call in mod["calls"]:
            target,status=None,"unresolved"
            parts=call["name"].split(".")
            b=binding(mod,call["scope"],parts[0]) if not mod["parse_error"] and not mod["parser_warnings"] else None
            if b and b["kind"]=="function" and len(parts)==1:
                target=b["id"]
            elif b and b["kind"]=="import":
                imp=mod["imports"][b["index"]]
                if imp["status"]=="external":
                    status="external"
                elif imp["status"]=="internal" and len(imp["targets"])==1:
                    dest=by_id.get(imp["targets"][0])
                    if dest and dest["language"] in {"JavaScript","TypeScript"} and not dest["parser_warnings"]:
                        symbol=b["symbol"]
                        if symbol=="*" and len(parts)==2:
                            target=dest["exports"].get(parts[1])
                        elif symbol=="*" and len(parts)==1 and imp["kind"]=="CommonJS require":
                            target=dest["exports"].get("default")
                        elif symbol!="*" and len(parts)==1:
                            target=dest["exports"].get(symbol)
            call.update(status="resolved" if target else status,target=target)
