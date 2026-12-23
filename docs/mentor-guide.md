# Learn RepoLens for interviews

## 1. AST

An AST is a tree representation of Python's syntactic structure. `ast.parse()` creates the tree; it does not run the source. RepoLens uses `ast.NodeVisitor` to visit function definitions, classes, imports and calls, retaining their line numbers.

Try opening `examples/shop/shop/main.py`, then compare to the Definitions and Calls tabs.

## 2. Dependency graph

Each parsed file becomes a node. If `orders.py` imports `pricing.py`, the directed edge is orders → pricing. The import resolver uses filenames, package names, relative import levels and import aliases. It does not install packages or import them.

## 3. Circular dependencies

Strongly connected components group nodes that can reach one another. The sample's inventory and events modules deliberately import one another. NetworkX returns a circular group. It does not prove that an actual runtime circular import error will occur.

## 4. Change impact

To predict files worth reviewing after changing a module, traverse the graph in reverse. Direct predecessors import it; other ancestors depend on it through intermediate nodes. Deduplicate them and exclude the selected module.

## 5. Security

The ZIP reader validates paths, rejects traversal and links, checks metadata and reads bounded source bytes in memory from a temporary compressed ZIP. It never extracts uploaded code. AST parsing runs in a child process that is terminated on timeout.

## Interview questions

1. **Why AST rather than regular expressions?** AST represents actual Python syntax and provides structured metadata, including scope and line positions.
2. **Why directed graph?** Import relationships are directional; A importing B doesn't imply the reverse.
3. **How do you detect cycles?** NetworkX strongly connected components. Any group of multiple mutually reachable nodes (or explicit self loop) is flagged.
4. **How do you resolve function calls?** Look up simple unambiguous lexical bindings, follow resolved imports and match known top-level functions; leave others unresolved.
5. **What's the effect of a change?** Potential downstream modules are reverse graph ancestors, not guaranteed failures.
6. **How do you prevent ZIP traversal?** Reject paths with absolute roots, parent components, Windows drive syntax, ambiguous paths and symlinks; never extract.
7. **What if the ZIP is malicious?** Limit compressed/decompressed data, entries, file size, source bytes, extracted evidence and runtime. Run analysis in a disposable worker.
8. **What makes the AI evidence-based?** Deterministic facts come directly from AST and graph evidence. Optional Ollama may rank existing fact IDs only; invalid output falls back.
9. **Why no database?** Local temporary analysis has a small bounded in-memory lifecycle; a persistent database would complicate privacy and setup.
10. **What would you improve?** More robust cross-module symbol resolution, additional language support, package layout handling, large-graph clustering, then secure deployment.

## Resume description

RepoLens — AI Codebase X-Ray | Python, AST, Tree-sitter, NetworkX, FastAPI, React, React Flow  
Built a local static-analysis workbench that parses mixed Python and web-language repositories from folders or ZIPs without executing source, resolves supported import and call relationships, visualizes dependency graphs, identifies strongly connected components and estimates change impact through reverse graph traversal. Added evidence-linked module inspection, secure archive limits and portable reports.

## Explaining the multi-language upgrade

Python AST works only for Python. Tree-sitter parses JavaScript and TypeScript using language grammars. A shared file/reference schema lets NetworkX consume relationships regardless of the parser. HTMLParser identifies literal script/stylesheet paths, and CSS grammar nodes identify @imports. Browser extension manifests provide declarative references; JSON and scripts are never executed. File-level resolution and function-level resolution are separate: a known import target does not prove the actual runtime function binding.
