"""Generate statements only from collected evidence, with source locations."""
from collections import Counter

def explain_module(mod):
    facts = []
    def fact(text, lines=()):
        facts.append({"id": f"f{len(facts)+1}", "text": text, "lines": sorted(set(line for line in lines if line is not None))})
    if mod["parse_error"]:
        fact("Source was read, but its parser could not analyze this file.")
        return facts
    fact(f"This {mod.get('language','Python')} file contains {len(mod['functions'])} function or method definitions and {len(mod['classes'])} class definitions.")
    for function in mod["functions"][:8]:
        params = ", ".join(function["parameters"]) or "no declared parameters"
        fact(f"Defines {function['qualified_name']} ({params}).", [function["line"]])
    for cls in mod["classes"][:5]:
        fact(f"Defines the class {cls['qualified_name']}.", [cls["line"]])
    for target in mod["dependencies"][:10]:
        lines = [i["line"] for i in mod["imports"] if target in i["targets"]]
        fact(f"References the internal module {target} through a static reference.", lines)
    if mod["dependents"]:
        fact(f"{len(mod['dependents'])} other uploaded modules statically reference this file.")
    counts = Counter(c["status"] for c in mod["calls"])
    if mod["calls"]:
        fact(f"Found {len(mod['calls'])} call sites: {counts['resolved']} statically resolved, {counts['external']} external, {counts['unresolved']} unresolved.")
    for call in [c for c in mod["calls"] if c["status"] == "resolved"][:6]:
        path, function = call["target"].split("::", 1)
        function = function.rsplit("@", 1)[0]
        fact(f"The call to {call['name']} can be statically linked to {function} in {path}.", [call["line"]])
    if mod["docstring"]:
        fact("The file provides its own module docstring; see the source for the author's description.")
    return facts
