"""Tree-sitter syntax analysis for JavaScript, JSX, TypeScript and TSX.

This is a static, deliberately limited name resolver, not a JavaScript engine
or TypeScript type checker. Uploaded code and configuration are never run.
"""
from pathlib import PurePosixPath
from tree_sitter import Language, Parser
import tree_sitter_javascript
import tree_sitter_typescript
from .languages import empty_module, reference

FUNCTION_TYPES = {"function_declaration", "generator_function_declaration", "function_expression",
                  "generator_function", "arrow_function", "method_definition"}
CLASS_TYPES = {"class_declaration", "class"}
# These scopes make local-shadow checking conservative, including conditional branches.
BLOCK_TYPES = {"statement_block", "for_statement", "for_in_statement", "catch_clause",
               "switch_statement", "class_body", "with_statement"}

def parser_for(path):
    ext = PurePosixPath(path).suffix.lower()
    grammar = (tree_sitter_typescript.language_tsx() if ext == ".tsx" else
               tree_sitter_typescript.language_typescript() if ext in {".ts", ".mts", ".cts"} else
               tree_sitter_javascript.language())
    return Parser(Language(grammar))

def text(node):
    return node.text.decode("utf-8", errors="replace") if node else ""

def literal(node):
    # Literal source specifiers only: do not infer interpolation or escaped names.
    if not node or node.type != "string" or any(n.type != "string_fragment" for n in node.named_children):
        return None
    raw = text(node)
    return raw[1:-1] if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "'\"" else None

def dotted(node):
    if not node:
        return None
    if node.type == "identifier":
        return text(node)
    if node.type == "member_expression":
        left = dotted(node.child_by_field_name("object"))
        right = node.child_by_field_name("property")
        if left and right and right.type in {"property_identifier", "identifier"}:
            return left + "." + text(right)
    return None

def pattern_names(node):
    """Extract binding names, not identifiers in type annotations/default values."""
    if not node:
        return []
    if node.type in {"identifier", "shorthand_property_identifier_pattern"}:
        return [text(node)]
    if node.type in {"required_parameter", "optional_parameter", "assignment_pattern", "pair_pattern"}:
        target = node.child_by_field_name("pattern") or node.child_by_field_name("left") or node.child_by_field_name("value")
        return pattern_names(target)
    if node.type in {"object_pattern", "array_pattern", "rest_pattern", "formal_parameters"}:
        return [name for child in node.named_children for name in pattern_names(child)]
    return []

class JSCollector:
    def __init__(self, module, root):
        self.mod = module
        self.root = root
        self.scopes = {"<module>": {"parent": None, "kind": "module", "bindings": {}}}
        self.pending_exports = []
        self.require_refs = []
        self.namespace_assignments = []
        self.common_exports = []
        self.common_resets = 0
        self.common_unsafe = False
        self.common_members = 0
        self.conditional = 0

    def bind(self, scope, name, item):
        if name:
            self.scopes[scope]["bindings"].setdefault(name, []).append(item)

    def scope(self, parent, node, kind):
        key = f"{kind}@{node.start_byte}"
        self.scopes[key] = {"parent": parent, "kind": kind, "bindings": {}}
        return key

    def nearest_function(self, scope):
        while self.scopes[scope]["kind"] not in {"module", "function"}:
            scope = self.scopes[scope]["parent"]
        return scope

    def import_ref(self, node, spec, scope, kind, **extra):
        i = len(self.mod["imports"])
        self.mod["imports"].append(reference(spec, node.start_point.row + 1, kind, scope=scope, **extra))
        return i

    def import_statement(self, node, scope):
        spec = literal(node.child_by_field_name("source"))
        if spec is None:
            return
        i = self.import_ref(node, spec, scope, "ES import")
        clause = next((n for n in node.named_children if n.type == "import_clause"), None)
        if any(c.type == "type" for c in node.children):
            self.mod["imports"][i]["kind"] = "TypeScript type import"
            return
        if clause:
            for part in clause.named_children:
                if part.type == "identifier":
                    self.bind(scope, text(part), {"kind": "import", "index": i, "symbol": "default"})
                elif part.type == "namespace_import":
                    ident = next((n for n in part.named_children if n.type == "identifier"), None)
                    self.bind(scope, text(ident), {"kind": "import", "index": i, "symbol": "*"})
                elif part.type == "named_imports":
                    for item in part.named_children:
                        if item.type == "import_specifier" and not any(c.type == "type" for c in item.children):
                            name = text(item.child_by_field_name("name"))
                            alias = text(item.child_by_field_name("alias")) or name
                            self.bind(scope, alias, {"kind": "import", "index": i, "symbol": name})

    def function(self, node, scope, qualifier, explicit_name=None, bind_name=False):
        name = explicit_name or text(node.child_by_field_name("name")) or "<anonymous>"
        # A byte offset distinguishes multiple anonymous callbacks on the same line.
        qual = ".".join([*qualifier, name])
        line = node.start_point.row + 1
        ident = f"{self.mod['path']}::{qual}@{line}:{node.start_point.column+1}"
        params_node = node.child_by_field_name("parameters") or node.child_by_field_name("parameter")
        params = pattern_names(params_node)
        self.mod["functions"].append({"id": ident, "name": name, "qualified_name": qual,
            "line": line, "end_line": node.end_point.row+1, "parameters": params, "docstring": "",
            "async": any(c.type == "async" for c in node.children), "scope": scope})
        if bind_name and name != "<anonymous>":
            self.bind(scope, name, {"kind": "function", "id": ident})
        inner = self.scope(scope, node, "function")
        for param in params:
            self.bind(inner, param, {"kind": "unknown"})
        # Named function expressions bind only inside their own body.
        if node.type in {"function_expression", "generator_function"} and node.child_by_field_name("name"):
            self.bind(inner, text(node.child_by_field_name("name")), {"kind": "function", "id": ident})
        body = node.child_by_field_name("body")
        if body:
            # Visit the body without adding a redundant outer block.
            for child in body.named_children if body.type == "statement_block" else [body]:
                self.visit(child, inner, [*qualifier, name])
        # Defaults may contain call expressions; visit with conservative function scope.
        if params_node:
            for child in params_node.named_children:
                if child.type in {"assignment_pattern", "required_parameter", "optional_parameter"}:
                    default = child.child_by_field_name("right") or child.child_by_field_name("value")
                    if default:
                        self.visit(default, inner, [*qualifier, name])
        return ident

    def visit(self, node, scope="<module>", qualifier=()):
        kind = node.type
        if kind == "import_statement":
            self.import_statement(node, scope)
            return
        if kind == "export_statement":
            src = node.child_by_field_name("source")
            type_only = any(c.type == "type" for c in node.children)
            if src:
                spec = literal(src)
                if spec is not None:
                    self.import_ref(node, spec, scope, "TypeScript type re-export" if type_only else "ES re-export")
                return
            if type_only:
                return
            decl = node.child_by_field_name("declaration")
            is_default = any(c.type == "default" for c in node.children)
            if decl:
                before = len(self.mod["functions"])
                self.visit(decl, scope, qualifier)
                # Record direct exports by names and resolve only unique module-scope bindings.
                if decl.type in {"function_declaration", "generator_function_declaration"}:
                    name = text(decl.child_by_field_name("name"))
                    if name:
                        self.pending_exports.append(("default" if is_default else name, name))
                    elif is_default and len(self.mod["functions"]) > before:
                        self.pending_exports.append(("default", {"kind":"function","id":self.mod["functions"][before]["id"]}))
                elif decl.type in {"lexical_declaration", "variable_declaration"}:
                    for var in decl.named_children:
                        if var.type == "variable_declarator":
                            for name in pattern_names(var.child_by_field_name("name")):
                                self.pending_exports.append((name, name))
                return
            clause = next((n for n in node.named_children if n.type == "export_clause"), None)
            if clause:
                for item in clause.named_children:
                    name = text(item.child_by_field_name("name"))
                    alias = text(item.child_by_field_name("alias")) or name
                    if name:
                        self.pending_exports.append((alias, name))
                return
            value = node.child_by_field_name("value") or next((n for n in node.named_children if n.type not in {"comment"}), None)
            if is_default and value:
                if value.type in FUNCTION_TYPES:
                    ident = self.function(value, scope, qualifier, explicit_name="default")
                    self.pending_exports.append(("default", {"kind":"function","id":ident}))
                elif value.type == "identifier":
                    self.pending_exports.append(("default", text(value)))
                else:
                    self.visit(value, scope, qualifier)
                return
        if kind in {"lexical_declaration", "variable_declaration"}:
            for child in node.named_children:
                if child.type != "variable_declarator":
                    self.visit(child,scope,qualifier)
                    continue
                target = child.child_by_field_name("name")
                value = child.child_by_field_name("value")
                names = pattern_names(target)
                bind_scope = self.nearest_function(scope) if kind == "variable_declaration" else scope
                if value and value.type in FUNCTION_TYPES and target and target.type == "identifier":
                    ident = self.function(value, scope, qualifier, explicit_name=text(target))
                    self.bind(bind_scope,text(target),{"kind":"function","id":ident})
                else:
                    before_imports=int(len(self.mod["imports"]))
                    if value:
                        self.visit(value,scope,qualifier)
                    is_require=(value and value.type=="call_expression"
                                and dotted(value.child_by_field_name("function"))=="require"
                                and len(self.mod["imports"])>before_imports
                                and self.mod["imports"][before_imports]["kind"]=="CommonJS require")
                    if is_require and target and target.type=="identifier":
                        self.bind(bind_scope,text(target),{"kind":"import","index":before_imports,"symbol":"*"})
                    elif is_require and target and target.type=="object_pattern":
                        for part in target.named_children:
                            if part.type=="shorthand_property_identifier_pattern":
                                self.bind(bind_scope,text(part),{"kind":"import","index":before_imports,"symbol":text(part)})
                            elif part.type=="pair_pattern":
                                key=part.child_by_field_name("key")
                                val=part.child_by_field_name("value")
                                if key and val and key.type=="property_identifier" and val.type=="identifier":
                                    self.bind(bind_scope,text(val),{"kind":"import","index":before_imports,"symbol":text(key)})
                                else:
                                    for name in pattern_names(part):
                                        self.bind(bind_scope,name,{"kind":"unknown"})
                            else:
                                for name in pattern_names(part):
                                    self.bind(bind_scope,name,{"kind":"unknown"})
                    else:
                        for name in names:
                            self.bind(bind_scope,name,{"kind":"unknown"})
            return
        if kind in FUNCTION_TYPES:
            self.function(node,scope,qualifier,bind_name=kind in {"function_declaration","generator_function_declaration"})
            return
        if kind in CLASS_TYPES:
            name = text(node.child_by_field_name("name")) or "<anonymous>"
            self.mod["classes"].append({"name":name,"qualified_name":".".join([*qualifier,name]),
                "line":node.start_point.row+1,"end_line":node.end_point.row+1,"docstring":""})
            self.bind(scope,name,{"kind":"unknown"})
            for sub in node.named_children:
                if sub.type == "class_body":
                    inner=self.scope(scope,sub,"block")
                    for child in sub.named_children:
                        self.visit(child,inner,[*qualifier,name])
            return
        if kind in {"assignment_expression", "augmented_assignment_expression", "update_expression"}:
            left=node.child_by_field_name("left") or node.child_by_field_name("argument")
            name=dotted(left)
            if name:
                # A write can alter an outer binding: mark all ancestor candidates ambiguous.
                self.namespace_assignments.append((scope,name.split(".")[0]))
                right = node.child_by_field_name("right")
                # Only explicit top-level CommonJS assignments with stable bindings.
                common=(name=="module.exports" or name=="exports" or name.startswith(("module.exports.","exports.")))
                top=(scope=="<module>" and kind=="assignment_expression" and right
                     and node.parent and node.parent.type=="expression_statement"
                     and node.parent.parent and node.parent.parent.type=="program")
                if common and not top:
                    self.common_unsafe=True
                if common and top:
                    if name=="exports":
                        self.common_unsafe=True
                    elif name=="module.exports":
                        self.common_resets+=1
                        if right.type=="identifier":
                            self.common_exports.append(("default",text(right)))
                        elif right.type=="object":
                            for item in right.named_children:
                                if item.type=="shorthand_property_identifier":
                                    self.common_exports.append((text(item),text(item)))
                                elif item.type=="pair":
                                    key=item.child_by_field_name("key")
                                    value=item.child_by_field_name("value")
                                    if key and value and key.type=="property_identifier" and value.type=="identifier":
                                        self.common_exports.append((text(key),text(value)))
                                    else:self.common_unsafe=True
                                else:self.common_unsafe=True
                        else:self.common_unsafe=True
                    elif right.type=="identifier":
                        self.common_members+=1
                        prefix="module.exports." if name.startswith("module.exports.") else "exports."
                        symbol=name[len(prefix):]
                        if "." not in symbol:
                            self.common_exports.append((symbol,text(right)))
                        else:self.common_unsafe=True
                    else:self.common_unsafe=True
            else:
                for name in pattern_names(left):
                    self.namespace_assignments.append((scope,name))
        if kind == "call_expression":
            fn=node.child_by_field_name("function")
            name=dotted(fn) or ("import" if fn and fn.type=="import" else "<dynamic expression>")
            args=node.child_by_field_name("arguments")
            if name in {"require","import"}:
                spec=literal(args.named_children[0]) if args and len(args.named_children)==1 else None
                index=self.import_ref(node,spec if spec is not None else "<dynamic specifier>",scope,
                    "CommonJS require" if name=="require" else "dynamic import",dynamic=spec is None)
                if name=="require":
                    self.require_refs.append((scope,index))
            self.mod["calls"].append({"name":name,"line":node.start_point.row+1,
                                      "column":node.start_point.column,"scope":scope})
        if kind in BLOCK_TYPES:
            inner=self.scope(scope,node,"block")
            if kind=="catch_clause":
                for name in pattern_names(node.child_by_field_name("parameter")):
                    self.bind(inner,name,{"kind":"unknown"})
            scope=inner
        for child in node.named_children:
            self.visit(child,scope,qualifier)

    def finish(self):
        # Resolve assignments after all declarations have been indexed.
        for scope,name in self.namespace_assignments:
            current=scope
            while current is not None:
                if name in self.scopes[current]["bindings"]:
                    self.bind(current,name,{"kind":"unknown"})
                    break
                current=self.scopes[current]["parent"]
        for scope,index in self.require_refs:
            current=scope
            while current is not None:
                if "require" in self.scopes[current]["bindings"]:
                    self.mod["imports"][index]["dynamic"]=True
                    break
                current=self.scopes[current]["parent"]
        root=self.scopes["<module>"]["bindings"]
        if ("module" not in root and "exports" not in root and not self.common_unsafe
            and self.common_resets <= 1 and not (self.common_resets and self.common_members)):
            self.pending_exports.extend(self.common_exports)
        for alias,source in self.pending_exports:
            binding=[source] if isinstance(source,dict) else root.get(source,[])
            if len(binding)==1 and binding[0]["kind"]=="function":
                if alias in self.mod["exports"]:
                    self.mod["exports"][alias]=None
                else:
                    self.mod["exports"][alias]=binding[0]["id"]
        self.mod["scopes"]=self.scopes

def parse_js(path,source,language):
    result=empty_module(path,source,language)
    tree=parser_for(path).parse(source.encode("utf-8"))
    if tree.root_node.has_error:
        result["parser_warnings"].append("Syntax tree contains errors; partial structural evidence only. Calls are not resolved in this file.")
    try:
        collector=JSCollector(result,tree.root_node)
        collector.visit(tree.root_node)
        collector.finish()
    except RecursionError:
        result=empty_module(path,source,language)
        result["parse_error"]="Syntax tree exceeds supported nesting depth."
    return result
