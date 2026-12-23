# RepoLens — AI Codebase X-Ray

**[Launch RepoLens online](https://repolens-my4a.onrender.com/)** · [Setup for private/local analysis](#run-locally-on-windows)

The live app is hosted on Render’s free plan. The first request after inactivity may take a minute. For a quick tour, choose the Python or web sample. Both sample workflows, dependency inspection, change impact, circular dependency reporting and JSON report download were verified on the deployed site.

Understand unfamiliar multi-language codebases before changing them. RepoLens is a local-first static analysis tool: select a source folder or upload a ZIP, inspect file and function relationships, locate circular imports, estimate potential change impact and export architecture reports. Uploaded source is never executed.

![RepoLens upload workspace](docs/screenshots/01-landing.png)

![RepoLens web dependency workspace](docs/screenshots/05-web-workspace.png)

## Features

- Select a project folder: browser-side source filtering automatically excludes datasets, virtual environments, generated files and other ignored files.
- ZIP archives up to 250 MiB, streamed to temporary disk storage, with bounded source-only reading and analysis.
- Python AST metadata plus Tree-sitter JavaScript, JSX, TypeScript and TSX parsing; HTML/CSS and selected JSON configuration references.
- Mixed-language graphs and per-language file filtering, including browser extension manifest references.
- Conservative import resolution and function-call candidates with explicit unresolved status.
- Interactive React Flow directed graph and searchable explorer.
- Module inspection: code, definitions, calls, import evidence, dependents and impact.
- NetworkX strongly connected components and reverse reachability.
- Deterministic evidence descriptions; optional localhost Ollama fact ranking.
- JSON and offline HTML architecture exports (source bodies excluded).

## Deploy the online edition (free Render plan)

A Dockerfile and Render Blueprint are included. The hosted edition serves the same UI and real analysis API at one HTTPS address. Select the free web-service plan; do not add paid services or payment options.

1. Sign in to [Render](https://dashboard.render.com/) with GitHub and choose **New → Blueprint**.
2. Select the RepoLens repository and its deployment branch. Render reads `render.yaml`.
3. Review the plan: one free Docker web service, without a database. Deploy.
4. When the service is live, open the assigned HTTPS address and try either bundled demo.

Free service startup and availability are subject to the hosting provider's limits. The first request after inactivity may take a minute. For public mode, source uploads require consent: only submit non-sensitive code you have permission to upload. The browser filters irrelevant files for folder input. The hosted service permits 50 MiB ZIPs, 300 supported source files, 8 MiB total source and 1 MiB per source file. Results are session-scoped, temporary (up to ten minutes, and may be evicted earlier), and the local Ollama endpoint is disabled. For confidential code or full local limits, use the local installation below.

## Requirements

Python 3.12 (tested) or Python 3.13 (Windows parser wheels verified; run locally to confirm). Node.js 20+ and npm are needed to rebuild the frontend. A prebuilt frontend is included in the downloadable release; no paid API keys are required.

## Run locally on Windows

Extract the release archive. Open the **RepoLens** folder in VS Code and use its PowerShell terminal:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

If you cloned source instead of extracting the prebuilt release, build the UI first:

```powershell
cd frontend
npm ci
npm run build
cd ..
```

Start the same-origin local server:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000** in your browser. Click **Try example** for the web project, **Try Python sample** for the Python demo, or choose **Choose folder** (recommended) or **Choose ZIP**. Folder selection can handle a project much larger than 250 MiB because non-source files are skipped before upload. ZIP archives can be up to 250 MiB; limits still apply to source analysis (1,000 supported files, 32 MiB total, 2 MiB per source file). Use Ctrl+C in the terminal to stop the server.

Alternatively run `setup.ps1` (defaults to Python 3.13; use `-PythonVersion 3.12` when needed) then `start.ps1` if PowerShell script execution is allowed. The manual commands above do not require changing execution policy.

For Linux/macOS use `python3.12 -m venv .venv` and `.venv/bin/python` in place of the Windows venv executable.

## Demo repositories

- `examples/shop.zip`: ten modules, a deliberate cycle, direct and transitive impact.
- `examples/minimal.zip`: three modules demonstrating direct function-call resolution.
- `examples/web.zip`: ten files across JavaScript, TypeScript, HTML, CSS and browser extension manifest JSON; twelve dependency edges.
- The files are also available in the corresponding example folders for reading.

## Development and tests

```powershell
.\.venv\Scripts\python.exe -m pytest backend\tests -v
```

For live frontend development, start the backend on port 8000 and run `npm run dev` in a second terminal from `frontend/`. Vite proxies the API.

Optional browser smoke test (requires Playwright's browser):

```powershell
.\.venv\Scripts\python.exe -m pip install playwright
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe frontend\tests\browser_smoke.py
```

The browser smoke test uses a separate local server on port 8765 and records screenshots. It can accept a preinstalled Chromium path through the `CHROMIUM_EXECUTABLE` environment variable.

## Optional Ollama

Not needed for analysis. Install a local model separately if desired, start Ollama on its default local port (11434), open a module's Overview, select **Rank evidence with Ollama**, enter an installed local model name and explicitly consent. No new claims from a model are accepted; it can reorder existing verified sentences, and invalid outputs use the deterministic fallback. Ensure your Ollama instance is configured for local-only execution. The live model integration has not been tested with an actual installed model.

## Documentation

- [Architecture and data flow](docs/architecture.md)
- [Known limitations and security boundaries](docs/limitations.md)
- [Testing and results](docs/testing.md)
- [Learning guide, resume wording, interview Q&A](docs/mentor-guide.md)

## Privacy and scope

The local edition binds to loopback. The hosted edition is a shared, resource-limited demonstration service; it is not a hardened production multi-tenant platform. It never executes uploaded source; results are session-scoped and held temporarily in memory. A static graph cannot guarantee runtime behavior or breaking changes. Sensitive data can exist inside Python code and metadata even after filename filters. Review uploads and reports accordingly.

## Roadmap

Public GitHub repository URLs, Java/C/C++/other parsers, richer symbol resolution, secure multi-user deployment, embeddings and repository Q&A.

## Git history

The downloadable release includes a sibling `RepoLens-history.bundle` containing the local development commits. To preserve that history when preparing a GitHub repository, clone the bundle into a new folder:

```powershell
git clone .\RepoLens-history.bundle RepoLens-source
```

Then add your own empty GitHub repository as a remote and push when ready. The bundle contains source and documentation, not generated frontend build output. The release ZIP includes the built frontend separately in the RepoLens folder. A project license has not been selected; choose the license before publishing. Third-party frontend notices are included.
