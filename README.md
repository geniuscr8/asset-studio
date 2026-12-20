# Asset Studio

[![CI](https://github.com/geniuscr8/asset-studio/actions/workflows/ci.yml/badge.svg)](https://github.com/geniuscr8/asset-studio/actions/workflows/ci.yml)
[![Deploy web UI](https://github.com/geniuscr8/asset-studio/actions/workflows/pages.yml/badge.svg)](https://github.com/geniuscr8/asset-studio/actions/workflows/pages.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

A client-side **HTML asset extractor** with a Python web backend and CLI. Drop
in an HTML file and it pulls out embedded CSS, JavaScript, inline SVG and
`data:` URIs into separate files, rewrites the references, previews the result
and exports everything as a ZIP.

## Layout

| Path | What it is |
|---|---|
| `debug/` | Standalone single-file web tool (`index.html`) plus sample input and engine tests (JS + TS) |
| `python_webapp/` | Python webapp: stdlib HTTP server (`app.py`), Python engine port (`engine.py`), CLI (`cli.py`), UI in `static/`, unittest suite |
| `android/` | WebView APK wrapper (Gradle project) around the standalone tool, built in CI |

The UI is also an installable PWA (`manifest.webmanifest` + `sw.js`), deployed to GitHub Pages.

## Features

- Extract inline `<style>` / `<css>` and `<script>` blocks, or run them separately.
- Extract inline `<svg>` and `data:` URIs from HTML, CSS and JS.
- Rewrite references with correct relative paths, remove `<base>` and CSP meta tags.
- Content-hashed asset filenames (optional), broken-reference reporting in the manifest.
- Live sandboxed preview with device sizes, per-asset downloads, CSS/JS downloads, manifest and ZIP export.
- GitHub Pro editor theme with a dark/light toggle, keyboard shortcuts.
- No third-party runtime dependencies (JSZip is optional for ZIP export; Font Awesome is optional for icons).

## Run

```bash
# one command: start the dev server and open the browser
bash launch.sh

# options
bash launch.sh --port 8080     # custom port
bash launch.sh --static       # serve the standalone debug/index.html tool
bash launch.sh --no-open      # server only

# or manually
cd python_webapp && python3 app.py --port 5174
# http://127.0.0.1:5174/
```

(The workspace is on `/sdcard`, which is mounted `noexec`, so call the script as
`bash launch.sh` rather than `./launch.sh`.)

# CLI
python3 python_webapp/cli.py page.html -o out/
python3 python_webapp/cli.py page.html --css-only --json
```

## Tests

```bash
node debug/test-engine.js
node --experimental-strip-types debug/test-engine.ts
cd python_webapp && python3 -m unittest discover -s tests
```

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Licensed under [MIT](LICENSE).
