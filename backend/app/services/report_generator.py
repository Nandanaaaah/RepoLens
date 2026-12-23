"""Portable reports excluding source text by default."""
import html
import json

def architecture_data(result):
    return {**result, "modules": [{k: v for k, v in m.items() if k != "source"}
                                 for m in result["modules"]]}

def export_json(result):
    return json.dumps(architecture_data(result), indent=2, ensure_ascii=False)

def export_html(result):
    e = lambda v: html.escape(str(v), quote=True)
    modules = []
    for mod in result["modules"]:
        imports = "".join(f"<li>{e(i.get('kind','Python import'))} · {e('Line '+str(i['line']) if i['line'] is not None else i.get('field','Document'))}: {e(i['name'])} — {e(i['status'])}</li>" for i in mod["imports"])
        functions = "".join(f"<li>{e(f['qualified_name'])} — lines {f['line']}–{f['end_line']}</li>" for f in mod["functions"])
        calls = "".join(f"<li>Line {c['line']}: {e(c['name'])} — {e(c['status'])} {e(c['target'] or '')}</li>" for c in mod["calls"])
        facts = "".join(f"<li>{e(f['text'])} {e(', '.join(map(str,f['lines'])))}</li>" for f in mod["explanation"])
        modules.append(f"""
        <section><h2>{e(mod['path'])}</h2><p>{e(mod.get('language','Python'))} · {mod['lines']} lines · {len(mod['functions'])} definitions</p>
        <h3>Dependencies</h3><p>{e(', '.join(mod['dependencies']) or 'None found')}</p>
        <h3>Potential impact ({mod['impact']['total']})</h3>
        <p>Direct: {e(', '.join(mod['impact']['direct']) or 'None')}</p>
        <p>Transitive: {e(', '.join(mod['impact']['transitive']) or 'None')}</p>
        <h3>Evidence</h3><ul>{facts}</ul><h3>Functions</h3><ul>{functions}</ul>
        <h3>Static references</h3><ul>{imports}</ul><h3>Call sites</h3><ul>{calls}</ul></section>""")
    stats = "".join(f"<li>{e(k.replace('_',' ').title())}: <strong>{v}</strong></li>" for k,v in result["stats"].items())
    languages = "".join(f"<li>{e(lang)}: {count} files</li>" for lang,count in result.get("languages",{}).items())
    cycles = "".join(f"<li>{e(' ↔ '.join(group))}</li>" for group in result["cycles"]) or "<li>None detected.</li>"
    warnings = "".join(f"<li>{e(w)}</li>" for w in result["warnings"]) or "<li>None.</li>"
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'"><title>RepoLens report</title>
    <style>body{{font:16px/1.6 system-ui,sans-serif;background:#10130e;color:#e7ece1;max-width:900px;margin:40px auto;padding:24px}}h1,h2,h3{{color:#adf77a}}section{{border-top:1px solid #41473b;padding:16px 0;overflow-wrap:anywhere}}li{{margin:5px 0}}p{{max-width:80ch}}@media print{{body{{background:white;color:black}}h1,h2,h3{{color:#234200}}}}</style></head>
    <body><h1>RepoLens · {e(result['name'])}</h1><p>Static architecture report. Import relationships and potential impact are heuristics, not proof of runtime behavior. Uploaded code is not executed. Source text is excluded; names and extracted metadata may still contain sensitive information.</p><h2>Overview</h2><ul>{stats}</ul><h2>Languages</h2><ul>{languages}</ul>
    <h2>Circular dependency groups</h2><ul>{cycles}</ul><h2>Warnings</h2><ul>{warnings}</ul>{''.join(modules)}</body></html>"""
