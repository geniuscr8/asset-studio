# Asset Studio - Python webapp

A dependency-free Python backend (standard library only: `http.server`) plus the
browser UI that does the extraction client-side.

## Run

```bash
cd python_webapp
python3 app.py --port 5174
# http://127.0.0.1:5174/
```

## Files

| File | Purpose |
|---|---|
| `app.py` | HTTP server + JSON API (`/api/extract`, `/api/collect`, `/api/preview`, `/api/download-zip`, `/api/health`) |
| `engine.py` | Python port of the extraction engine (data URIs, CSS/JS/SVG extraction, dedupe, manifest, preview) |
| `static/index.html` | The web UI (GitHub Pro editor theme, dark/light toggle, animations, Font Awesome icons) |
| `tests/test_engine.py` | Python engine tests (`python3 -m unittest discover -s tests`) |

## API

- `GET  /api/health` - health check.
- `POST /api/extract` - body: HTML file (raw or multipart `file`); query flags `extractCss`, `extractJs`, `extractSvg`, `extractData` (default all true). Returns JSON with base64 files, records, manifest and preview HTML.
- `POST /api/collect?kind=css|js` - extract only CSS (`<style>`/`<css>`) or JS (`<script>`) blocks, returning per-block files + `combined.css|js`.
- `POST /api/preview` - returns the inlined preview HTML.
- `POST /api/download-zip` - returns a ZIP of the rewritten site + `manifest.txt`.

Uploads are capped at 10 MB. Nothing is written to disk; everything is processed in memory.
