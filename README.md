# Asset Studio

A client-side **HTML asset extractor** with a Python web backend. Drop in an
HTML file and it pulls out embedded CSS, JavaScript, inline SVG and `data:`
URIs into separate files, rewrites the references, previews the result and
exports everything as a ZIP.

## Layout

| Path | What it is |
|---|---|
| `debug/` | Standalone single-file web tool (`index.html`) plus sample input and engine tests (JS + TS) |
| `python_webapp/` | Python webapp: stdlib HTTP server (`app.py`), Python engine port (`engine.py`), UI in `static/`, unittest suite |

## Features

- Extract inline `<style>` / `<css>` and `<script>` blocks, or run them separately.
- Extract inline `<svg>` and `data:` URIs from HTML, CSS and JS.
- Rewrite references with correct relative paths, remove `<base>` and CSP meta tags.
- Live sandboxed preview, per-asset downloads, CSS/JS downloads, manifest and ZIP export.
- GitHub Pro editor theme with a dark/light toggle.
- No third-party runtime dependencies (JSZip is optional for ZIP export; Font Awesome is optional for icons).

## Run

```bash
# standalone tool: open debug/index.html in a browser

# python webapp
cd python_webapp
python3 app.py --port 5174
# http://127.0.0.1:5174/
```

## Tests

```bash
node debug/test-engine.js
node --experimental-strip-types debug/test-engine.ts
cd python_webapp && python3 -m unittest discover -s tests
```
