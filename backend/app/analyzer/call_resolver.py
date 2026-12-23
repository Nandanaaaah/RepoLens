"""Resolve only simple unambiguous name bindings; avoid dynamic execution."""
def binding(mod, scope, name):
    scopes = mod["scopes"]
    if scope not in scopes:
        return None
    skip_class = False
    while scope is not None:
        record = scopes[scope]
        if not (skip_class and record["kind"] == "class"):
            bindings = record["bindings"]
            if "*" in bindings:
                return None
            if name in bindings:
                items = bindings[name]
                return items[0] if len(items) == 1 else None
        if record["kind"] == "function":
            skip_class = True
        scope = record["parent"]
    return None

def resolve_calls(modules, index):
    by_id = {m["id"]: m for m in modules}
    def function_at(module, name):
        if len(index.get(module, [])) != 1:
            return None
        target = by_id[index[module][0]]
        b = binding(target, "<module>", name)
        return b["id"] if b and b["kind"] == "function" else None
    for mod in modules:
        for call in mod["calls"]:
            parts = call["name"].split(".")
            b = binding(mod, call["scope"], parts[0])
            target, status = None, "unresolved"
            if b and b["kind"] == "function" and len(parts) == 1:
                target = b["id"]
            elif b and b["kind"] == "import":
                imp = mod["imports"][b["index"]]
                if imp["status"] in ("stdlib", "external"):
                    status = "external"
                elif imp["status"] == "internal":
                    if imp["from"]:
                        if len(parts) == 1:
                            target = function_at(imp["absolute"], imp["name"])
                        elif len(parts) == 2:
                            sub = imp["absolute"] + "." + imp["name"]
                            if any(by_id[p]["module_name"] == sub for p in imp["targets"]):
                                target = function_at(sub, parts[1])
                    elif len(parts) >= 2:
                        prefix = imp["absolute"] if imp["alias"] else parts[0]
                        module = ".".join([prefix] + parts[1:-1])
                        if module == imp["absolute"]:
                            target = function_at(module, parts[-1])
            call.update(status="resolved" if target else status, target=target)
