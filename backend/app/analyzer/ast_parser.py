"""Collect evidence from AST nodes and conservative lexical binding records."""
import ast

def dotted(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        prefix = dotted(node.value)
        return f"{prefix}.{node.attr}" if prefix else None
    return None

class Collector(ast.NodeVisitor):
    def __init__(self, path):
        self.path = path
        self.scope = "<module>"
        self.scopes = {"<module>": {"parent": None, "kind": "module", "bindings": {}}}
        self.imports, self.functions, self.classes, self.calls = [], [], [], []
        self.conditional = 0

    def bind(self, name, item):
        if self.conditional:
            item = {"kind": "unknown"}
        self.scopes[self.scope]["bindings"].setdefault(name, []).append(item)

    def enter(self, key, kind):
        old = self.scope
        self.scopes[key] = {"parent": old, "kind": kind, "bindings": {}}
        self.scope = key
        return old

    def visit_FunctionDef(self, node):
        qual = node.name if self.scope == "<module>" else f"{self.scopes[self.scope].get('qual', self.scope)}.{node.name}"
        key = f"{qual}@{node.lineno}"
        ident = f"{self.path}::{key}"
        self.bind(node.name, {"kind": "function", "id": ident})
        args = node.args
        params = [a.arg for a in args.posonlyargs + args.args + args.kwonlyargs]
        params += [a.arg for a in [args.vararg, args.kwarg] if a]
        self.functions.append({"id": ident, "name": node.name, "qualified_name": qual,
                               "line": node.lineno, "end_line": node.end_lineno,
                               "parameters": params, "docstring": (ast.get_docstring(node) or "")[:1000],
                               "async": isinstance(node, ast.AsyncFunctionDef), "scope": self.scope})
        for expression in node.decorator_list + args.defaults + [v for v in args.kw_defaults if v]:
            self.visit(expression)
        old, conditional = self.enter(key, "function"), self.conditional
        self.scopes[key]["qual"] = qual
        self.conditional = 0
        for param in params:
            self.bind(param, {"kind": "unknown"})
        for statement in node.body:
            self.visit(statement)
        self.scope, self.conditional = old, conditional

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node):
        qual = node.name if self.scope == "<module>" else f"{self.scopes[self.scope].get('qual',self.scope)}.{node.name}"
        key = f"{qual}@{node.lineno}"
        self.bind(node.name, {"kind": "unknown"})
        self.classes.append({"name": node.name, "qualified_name": qual, "line": node.lineno,
                             "end_line": node.end_lineno, "docstring": (ast.get_docstring(node) or "")[:1000]})
        for expression in node.bases + node.decorator_list:
            self.visit(expression)
        old = self.enter(key, "class")
        self.scopes[key]["qual"] = qual
        for statement in node.body:
            self.visit(statement)
        self.scope = old

    def visit_Import(self, node):
        for alias in node.names:
            self.add_import(node, alias, None, 0)

    def visit_ImportFrom(self, node):
        for alias in node.names:
            self.add_import(node, alias, node.module, node.level)

    def add_import(self, node, alias, module, level):
        is_from = isinstance(node, ast.ImportFrom)
        item = {"name": alias.name, "alias": alias.asname, "module": module,
                "level": level, "from": is_from, "line": node.lineno, "scope": self.scope,
                "conditional": bool(self.conditional)}
        index = len(self.imports)
        self.imports.append(item)
        name = alias.asname or (alias.name if is_from else alias.name.split(".")[0])
        self.bind(name, {"kind": "import", "index": index})

    def visit_Call(self, node):
        self.calls.append({"name": dotted(node.func) or "<dynamic expression>", "line": node.lineno,
                           "scope": self.scope, "column": node.col_offset})
        self.generic_visit(node)

    def visit_Name(self, node):
        if isinstance(node.ctx, (ast.Store, ast.Del)):
            self.bind(node.id, {"kind": "unknown"})

    def visit_Attribute(self, node):
        if isinstance(node.ctx, (ast.Store, ast.Del)):
            name = dotted(node)
            if name:
                self.bind(name.split(".")[0], {"kind": "unknown"})
        self.generic_visit(node)

    def visit_Global(self, node):
        for n in node.names:
            self.bind(n, {"kind": "unknown"})

    visit_Nonlocal = visit_Global

    def visit_ExceptHandler(self, node):
        if node.name:
            self.bind(node.name, {"kind": "unknown"})
        self.generic_visit(node)

    def visit_MatchAs(self, node):
        if node.name:
            self.bind(node.name, {"kind": "unknown"})
        self.generic_visit(node)

    def visit_MatchStar(self, node):
        if node.name:
            self.bind(node.name, {"kind": "unknown"})

    def visit_MatchMapping(self, node):
        if node.rest:
            self.bind(node.rest, {"kind": "unknown"})
        self.generic_visit(node)

    def visit_Lambda(self, node):
        # No lexical inference for lambda/comprehension bodies.
        for child in ast.walk(node):
            if isinstance(child, ast.Call):
                self.calls.append({"name": dotted(child.func) or "<dynamic expression>",
                                   "line": child.lineno, "scope": "<dynamic>", "column": child.col_offset})

    visit_ListComp = visit_Lambda
    visit_SetComp = visit_Lambda
    visit_DictComp = visit_Lambda
    visit_GeneratorExp = visit_Lambda

    def visit_If(self, node):
        self.conditional += 1
        self.generic_visit(node)
        self.conditional -= 1

    visit_For = visit_AsyncFor = visit_While = visit_Try = visit_TryStar = visit_Match = visit_If

def parse_module(path: str, source: str) -> dict:
    result = {"id": path, "path": path, "source": source, "lines": len(source.splitlines()),
              "docstring": "", "functions": [], "classes": [], "imports": [], "calls": [],
              "scopes": {}, "parse_error": None}
    try:
        tree = ast.parse(source, filename=path, feature_version=(3, 12))
        collector = Collector(path)
        collector.visit(tree)
        result.update(docstring=(ast.get_docstring(tree) or "")[:1500],
                      functions=collector.functions, classes=collector.classes, imports=collector.imports,
                      calls=collector.calls, scopes=collector.scopes)
    except (SyntaxError, ValueError, RecursionError) as exc:
        result["parse_error"] = f"{type(exc).__name__}: {getattr(exc, 'msg', str(exc))}"[:300]
    return result
