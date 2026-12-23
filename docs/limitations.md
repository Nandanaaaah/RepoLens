# Known limitations

- This is a local developer tool, **not a hardened public multi-tenant service**. Bind to loopback. A public deployment needs authentication, isolation, rate limiting, safer multi-tenant storage, and security review.
- Python 3.12 syntax only. Parse errors remain visible; the rest of the repository can still be analyzed.
- Static calls are candidate definitions, not guaranteed runtime targets. Dynamic dispatch, attribute mutation across modules, monkey-patching, decorators, inheritance, reflection, wildcard imports, complex scopes and dynamic import patterns can defeat inference. Most unsupported calls remain unresolved. Built-in calls without explicit imports are also left unresolved.
- Import resolution uses common archive-root/package/src conventions. Namespace packages, dynamic import paths, import hooks, implicit package initializer execution, multiple roots and unusual build systems are not fully modeled. Conditional imports are syntactic evidence, not necessarily executed imports. An apparent external dependency is not proof of installation.
- Circular groups describe static mutual reachability, not guaranteed runtime import failures.
- Impact is reverse reachability over resolved explicit imports, not a runtime failure probability, semantic diff or test coverage estimate.
- Reports contain structural metadata, names and extracted docstrings. Source bodies are excluded from exports but metadata can still contain secrets. Filename and path filters cannot detect all credentials embedded in Python code. Do not submit code you lack permission to analyze.
- ZIP limits: 20 MiB input, 100 MiB declared expanded size, 2,000 entries, 500 Python candidates, 1 MiB/file, 16 MiB Python bytes and 40,000 extracted relationship records. Worker deadline 60 seconds. Linux supports additional resource limits; Windows process memory is not hard capped.
- Ollama is disabled by default. Only an explicitly selected installed non-cloud-named local model receives structural evidence. It can rank but cannot inject new explanation text. The user must ensure their Ollama installation itself is configured for local-only operation. No live model test was run.
- Local API and UI use no paid services. Direct public GitHub URL ingestion, other languages, embeddings and Q&A are future enhancements.
- Results and source are temporarily held in this local server process and expire after one hour; new analyses can evict older results. Restarting clears memory.
