"""Extract static web references without rendering HTML, CSS or JSON."""
import json
import re
from html.parser import HTMLParser
from pathlib import PurePosixPath
from tree_sitter import Language, Parser
import tree_sitter_css
from .languages import empty_module, reference

class MarkupReader(HTMLParser):
    def __init__(self, result):
        super().__init__(convert_charrefs=True)
        self.result=result

    def handle_starttag(self,tag,attrs):
        line=self.getpos()[0]
        props=dict(attrs)
        spec=None
        kind=None
        if tag=="script" and props.get("src"):
            spec,kind=props["src"],"HTML script"
        elif tag=="link" and props.get("href"):
            rel=set((props.get("rel") or "").lower().split())
            if rel & {"stylesheet","modulepreload"}:
                spec,kind=props["href"],"HTML stylesheet" if "stylesheet" in rel else "HTML module preload"
        elif tag=="iframe" and props.get("src"):
            spec,kind=props["src"],"HTML frame"
        elif tag=="base" and props.get("href"):
            self.result["parser_warnings"].append("HTML base URL is present; relative references are left unresolved.")
            self.result["has_base"]=True
        if spec:
            self.result["imports"].append(reference(spec,line,kind,web_path=True))

    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)

def parse_html(path,source):
    result=empty_module(path,source,"HTML")
    try:
        parser=MarkupReader(result)
        parser.feed(source)
        parser.close()
    except (ValueError,RecursionError):
        result["parse_error"]="HTML tokenizer could not process this document."
    if result.get("has_base"):
        for item in result["imports"]:
            item["dynamic"]=True
    return result

def parse_css(path,source):
    result=empty_module(path,source,"CSS")
    tree=Parser(Language(tree_sitter_css.language())).parse(source.encode("utf-8"))
    if tree.root_node.has_error:
        result["parser_warnings"].append("CSS parser reported syntax recovery; only literal @import references are mapped.")
    # Only @import syntax nodes count. Extract the first quoted or simple URL
    # literal within the node, never scan comments or arbitrary declarations.
    stack=[tree.root_node]
    while stack:
        node=stack.pop()
        if node.type=="import_statement":
            snippet=node.text.decode("utf-8",errors="replace")
            quoted=re.match(r"""@import\s+(?:url\(\s*)?(['"])([^'"\\\r\n]+)\1""",snippet,re.I)
            bare=re.match(r"""@import\s+url\(\s*([^\s'"()\\]+)\s*\)""",snippet,re.I)
            if quoted or bare:
                spec=quoted.group(2) if quoted else bare.group(1)
                result["imports"].append(reference(spec,node.start_point.row+1,"CSS @import",web_path=True))
            continue
        stack.extend(reversed(node.named_children))
    return result

def parse_config(path,source):
    result=empty_module(path,source,"JSON")
    try:
        obj=json.loads(source)
    except (ValueError,RecursionError) as exc:
        result["parse_error"]=f"Invalid JSON: {str(exc)[:200]}"
        return result
    if not isinstance(obj,dict):
        result["parse_error"]="Expected a JSON object for project configuration."
        return result
    # Compute evidence line only when a literal occurrence is unambiguous.
    locations={}
    for match in re.finditer(r'"(?:[^"\\]|\\.)*"',source):
        try:
            value=json.loads(match.group())
        except ValueError:
            continue
        locations.setdefault(value,[]).append(match.start())
    def add(value,kind,field,web_path=True):
        if not isinstance(value,str) or not value or len(value)>512:
            return
        offsets=locations.get(value,[])
        line=source.count("\n",0,offsets[0])+1 if len(offsets)==1 else None
        result["imports"].append(reference(value,line,kind,web_path=web_path,field=field,
                                          dynamic=any(c in value for c in "*{}")))
    def entries(values,kind,field):
        if isinstance(values,list):
            for v in values:
                add(v,kind,field)
    if PurePosixPath(path).name.lower()=="manifest.json":
        background=obj.get("background")
        if isinstance(background,dict):
            add(background.get("service_worker"),"Extension background","background.service_worker")
            add(background.get("page"),"Extension background","background.page")
            entries(background.get("scripts"),"Extension background","background.scripts")
        for key in ("action","browser_action","page_action"):
            value=obj.get(key)
            if isinstance(value,dict):
                add(value.get("default_popup"),"Extension popup",key+".default_popup")
        scripts=obj.get("content_scripts")
        if isinstance(scripts,list):
            for i,record in enumerate(scripts):
                if isinstance(record,dict):
                    entries(record.get("js"),"Extension content script",f"content_scripts[{i}].js")
                    entries(record.get("css"),"Extension content style",f"content_scripts[{i}].css")
        for key in ("options_page","devtools_page"):
            add(obj.get(key),"Extension page",key)
        for key in ("options_ui","side_panel"):
            record=obj.get(key)
            if isinstance(record,dict):
                add(record.get("page") if key=="options_ui" else record.get("default_path"),"Extension page",key)
        overrides=obj.get("chrome_url_overrides")
        if isinstance(overrides,dict):
            for key in ("newtab","bookmarks","history"):
                add(overrides.get(key),"Extension page","chrome_url_overrides."+key)
        resources=obj.get("web_accessible_resources")
        if isinstance(resources,list):
            for item in resources:
                if isinstance(item,dict):
                    entries(item.get("resources"),"Extension resource","web_accessible_resources")
                else:
                    add(item,"Extension resource","web_accessible_resources")
    elif PurePosixPath(path).name.lower()=="package.json":
        for key in ("main","module","types","typings","browser"):
            add(obj.get(key),"Package entry",key)
        exports=obj.get("exports")
        if isinstance(exports,str):
            add(exports,"Package export","exports")
        # Package scripts and config are data only, never executed.
        for key in ("dependencies","devDependencies","peerDependencies","optionalDependencies"):
            value=obj.get(key)
            if isinstance(value,dict):
                for name in value:
                    add(name,"Declared package",key,web_path=False)
    return result
