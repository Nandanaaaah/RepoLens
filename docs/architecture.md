# RepoLens architecture

```mermaid
flowchart TD
  U[React workspace / source-only folder ZIP] -->|Raw ZIP over local HTTP| API[FastAPI / temporary ZIP]
  API -->|Bounded bytes and timeout| W[Disposable Python worker]
  W --> Z[ZIP validation / bounded source reads]
  Z --> A[Python AST and web parser dispatch]
  A --> I[Python module / JS lexical and path index]
  I --> R[Import / path / call resolution]
  R --> G[NetworkX directed graph]
  G --> E[Evidence summaries]
  E --> API
  API --> U
  U -->|Selected module| P[Inspector / impact]
  API -->|Explicit consent only| O[Optional localhost Ollama: ranks existing facts]
  API --> J[JSON and offline HTML]
```

## Data contract

- A module's ID is its normalized relative path.
- A function's ID includes the module path, qualified name and starting line.
- Each import keeps its name, alias, scope, line, classification and internal targets.
- Each dependency edge points **importer → imported** and contains supporting import lines.
- Each call keeps its name, line, scope, status and a target only when a supported binding resolves.
- Circular groups are strongly connected components with multiple members or explicit self loops.
- Impact is the set of graph ancestors, split into immediate predecessors and remaining ancestors.
- The source text is returned to the local UI but is omitted from architecture exports.
- Temporary analysis sessions are UUID-keyed, max 3 results, TTL one hour.

## Main files

| File | Responsibility |
|---|---|
| `archive_reader.py` | Validate ZIP metadata and read eligible text without extraction. |
| `ast_parser.py` | Walk syntax tree and collect names/scopes/imports/calls. |
| `import_resolver.py` | Find known module paths; distinguish stdlib/external/unresolved. |
| `call_resolver.py` | Resolve conservative static candidate function bindings. |
| `graph_engine.py` | NetworkX strongly connected components and ancestors. |
| `pipeline.py` | Build result and evidence records. |
| `worker.py` | Disposable parser process with time and optional POSIX resource caps. |
| `main.py` | HTTP API, TTL and same-origin static frontend. |
| `report_generator.py` | Escape and export metadata. |
| `ollama_client.py` | Optional local model orders verified facts; no generated claims accepted. |
| `frontend/src/main.jsx` | React Flow canvas, explorer, inspector and controls. |

## Multi-language dispatch (v0.2.0)

- `languages.py`: supported file suffixes and common schema.
- `js_parser.py`: Tree-sitter JavaScript/JSX/TypeScript/TSX parse; declarations, literal references and conservative scope bindings.
- `web_parser.py`: HTMLParser file references, Tree-sitter CSS @imports, selected JSON manifest/package metadata.
- `web_resolver.py`: exact/unambiguous file paths and explicit export-based call candidates.
- Result schema 1.1 adds a language to each module and a repository-level language count. Web edge records include reference kinds. Config references may carry a field path and a null source line if not uniquely located.

## Source-folder input (v0.3.0)

The browser checks file names and sizes before reading source; ignored files are not included in the stored ZIP it builds. CRC32 and standard ZIP headers preserve paths and bytes for the existing server-side validation. The API streams the compressed ZIP into a temporary file, hands its path to the isolated parser worker, and removes the temporary file after analysis. Only eligible source members are ever decompressed. Skipped counts from folder selection are included in analysis warnings. Both workflows use the same static parsers and graph pipeline.
