# Verification record

Environment: Python 3.12.16, Node.js 24.24.0, Vite 6.4.6, Chromium headless in Linux.

## Backend pytest

Command: `python -m pytest backend/tests -q`

Result: **38 passed, 2 warnings**. Warnings originated from installed pytest/AnyIO compatibility and FastAPI/Starlette TestClient deprecations, not failing application assertions.

Coverage of scenarios: valid ZIP, malformed archives, traversal and Windows path ambiguity, duplicate case paths, symlink, size limits, ignored credentials and build directories, non-execution sentinel, AST definitions, alias and relative import resolution, dynamic and ambiguous calls, syntax errors, circular groups and self loops, impact, no invented external edges, escaped reports, end-to-end API, API rejection, demo, Ollama fallback and consent.

## Frontend production build

Command: `npm run build` from `frontend`.

Result: **Passed** (Vite production build).

## Browser smoke test

Command: `python frontend/tests/browser_smoke.py` with a compatible local headless Chromium executable.

Result: **Passed.** Real demo produced 10 module nodes and 11 edges; file search, selection, source view, calls inspection, impact filter, circular group filter/report, JSON and HTML downloads, actual ZIP upload and graph node selection all worked. No browser JavaScript errors were recorded. Mobile landing had no horizontal overflow.

Screenshots in `docs/screenshots/` are captured from the running application, with the bundled demonstration data.

## Not verified

Live local Ollama model generation, actual Windows host execution, high-concurrency/public deployment and large real-world repositories. The Python test client emitted two dependency deprecation warnings; they do not invalidate tests. Static-analysis approximations are documented in limitations.

## Self-analysis

A ZIP containing RepoLens's backend Python source, backend tests and the minimal demo was analyzed directly using the core pipeline. It produced 20 modules, 19 internal dependency edges, 87 function/method definitions, 3 classes, 541 call sites (96 resolved, 357 unresolved, 88 external), and no parse errors in approximately 0.031 seconds in this environment. This is not a scalability benchmark.

## v0.2.0 mixed-language release

- **66 pytest cases passed**, including all 38 original tests and 28 new cases for JSX/TSX and JS/TS extensions, imports/aliases/exports, shadowing, CommonJS, dynamic imports, circular groups, HTML/CSS references, JSON configuration, ignored assets, non-execution and web API reports. Same two dependency warnings.
- Vite production build passed.
- Browser smoke test passed both real demo workflows, language filtering, Python and mixed JS/TS/HTML ZIP uploads, module selection, call resolution, graph inspection, impact and circular reports, exports, responsive landing. Zero browser JavaScript errors.
- The web example yielded 10 files in 5 formats, 12 reference edges, 6 function definitions, 6 resolved call sites and 2 unresolved calls.
- Successfully downloaded prebuilt Windows 64-bit CPython 3.13 wheels of tree-sitter 0.26.1, tree-sitter-javascript 0.25.0, tree-sitter-typescript 0.23.2, and tree-sitter-css 0.25.0. Actual Windows/Python 3.13 execution is still unverified.

## v0.3.0 folder and large ZIP release

- **70 pytest tests passed** (Python 3.12.16 on Linux; two third-party deprecation warnings).
- A real 25 MiB ZIP, larger than the previous 20 MiB limit, analysed successfully through the local API.
- A ZIP containing a 101 MiB declared satellite image was analysed with a test guard confirming that the image and virtual environment file were never opened or decompressed.
- Oversize ZIP rejection provides the folder alternative, and folder skip counts appear in the results.
- Full Chromium/Playwright smoke suite passed, including previous Python and mixed-language ZIP uploads, demos, graph interactions, inspector, calls, impact, circular report, exports, and mobile landing.
- A synthetic ForestWatch-style directory exceeding 263 MiB was selected through the browser folder picker. Only two eligible Python files were uploaded (request body under 2 KiB); four irrelevant/oversized files were skipped and nested source paths were preserved. No browser JavaScript errors were recorded.
- Windows runtime and the user's actual ForestWatch-AI repository remain untested.

## v0.4.0 hosted edition

- Local regression suite: 70 passed, 5 hosted-specific tests skipped.
- Hosted suite: 5 passed, covering secure cookies, explicit hosted upload consent, separate visitors, owned report access/deletion, hosted demos, disabled Ollama, cross-site request rejection, archive limit, rate limit and per-session replacement.
- Full local browser smoke suite passed again with unchanged local limits and no browser JavaScript errors.
- Hosted Chromium smoke test against a TLS-enabled local server passed sample analysis, disabled uploads until consent, actual source-filtered folder submission (60 MiB ignored binary), resolved calls, JSON report download, separate visitor access denial and no JavaScript errors.
- Vite production build passed.
- A multi-stage Dockerfile and free Render Blueprint are provided. A Docker daemon and actual Render service were not available for testing in this environment; public cloud deployment, cold starts and capacity still require verification.

Hosted tests:
```bash
REPOLENS_HOSTED=1 python -m pytest backend/tests/test_hosted.py -q
python frontend/tests/browser_hosted_smoke.py
```
