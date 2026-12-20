# Asset Studio

[![CI](https://github.com/geniuscr8/asset-studio/actions/workflows/ci.yml/badge.svg)](https://github.com/geniuscr8/asset-studio/actions/workflows/ci.yml)
[![Deploy web UI](https://github.com/geniuscr8/asset-studio/actions/workflows/pages.yml/badge.svg)](https://github.com/geniuscr8/asset-studio/actions/workflows/pages.yml)
[![Android APK](https://github.com/geniuscr8/asset-studio/actions/workflows/android.yml/badge.svg)](https://github.com/geniuscr8/asset-studio/actions/workflows/android.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

A client-side **HTML asset extractor** with a Python web backend, a CLI and an
Android app. Drop in an HTML file and it pulls out embedded CSS, JavaScript,
inline SVG and `data:` URIs into separate files, rewrites the references,
previews the result and exports everything as a ZIP.

**Try it:** [Web app](https://geniuscr8.github.io/asset-studio/) ·
[Android APK](https://github.com/geniuscr8/asset-studio/releases/latest/download/asset-studio.apk)

## Screenshots

<p align="center">
  <img src="docs/screenshots/main-dark.png" width="49%" alt="Main UI, dark theme">
  <img src="docs/screenshots/main-light.png" width="49%" alt="Main UI, light theme">
</p>
<p align="center">
  <img src="docs/screenshots/intro-1-welcome.png" width="32%" alt="Welcome screen">
  <img src="docs/screenshots/intro-2-pipeline.png" width="32%" alt="Asset pipeline">
  <img src="docs/screenshots/intro-3-howto.png" width="32%" alt="How to use it">
</p>
<p align="center">
  <img src="docs/screenshots/phone-dark.png" width="26%" alt="Phone layout">
</p>

## Features

**Extraction**

- Inline `<style>` / `<css>` and `<script>` blocks, together or separately (CSS-only / JS-only modes).
- Inline `<svg>` and `data:` URIs from HTML, CSS and JavaScript.
- Optional content-hashed asset filenames.
- Optional download of external `http(s)` assets in the CLI (`--fetch-remote`).

**Rewriting**

- References rewritten with correct relative paths.
- `<base>` and CSP meta tags removed.
- Broken references reported in the manifest.

**Preview & export**

- Live sandboxed preview with phone / tablet / desktop sizes.
- Per-asset downloads, CSS/JS downloads, manifest view.
- ZIP export of the rewritten page and all extracted assets.

**Experience**

- Dark / light theme toggle.
- Keyboard shortcuts and a first-run intro.
- Installable PWA that works offline (`manifest.webmanifest` + service worker).
- Android WebView app for on-device use.

## Quick start

### Web app / PWA

Open <https://geniuscr8.github.io/asset-studio/> and use it right away, or
install it from the browser menu as an app. Everything runs locally in the
browser.

### Android

Download [`asset-studio.apk`](https://github.com/geniuscr8/asset-studio/releases/latest/download/asset-studio.apk)
and install it (enable "install unknown apps" for your browser/file manager).
The Android app works fully offline.

### Local webapp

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

The workspace may be on `/sdcard`, which is mounted `noexec`, so call scripts as
`bash launch.sh` rather than `./launch.sh`.

### Standalone single file

`debug/index.html` is a self-contained tool: open it directly in a browser, or
serve it with `bash launch.sh --static`.

## CLI

```bash
# basic: writes page_assets/ next to the input
python3 python_webapp/cli.py page.html

# choose an output directory
python3 python_webapp/cli.py page.html -o out/

# CSS only, machine-readable summary
python3 python_webapp/cli.py page.html --css-only --json

# stdin to stdout-friendly output with hashed names and an audit
cat page.html | python3 python_webapp/cli.py - --hash-names --audit
```

| Option | Meaning |
|---|---|
| `-o, --out DIR` | Output directory (default: `<name>_assets` next to the input) |
| `--css-only` / `--js-only` | Extract only CSS or only JS |
| `--no-css`, `--no-js`, `--no-svg`, `--no-data` | Skip individual asset kinds |
| `--hash-names` | Content-hashed asset filenames |
| `--fetch-remote` | Download external `http(s)` assets and rewrite them |
| `--audit` | Print an asset size/kind audit |
| `--no-manifest` | Do not write `manifest.txt` |
| `--json` / `--quiet` | Machine-readable / silent output |

Pass `-` as the input to read from stdin. Multiple input files are processed
in one run.

## Project layout

| Path | What it is |
|---|---|
| `debug/` | Standalone single-file web tool (`index.html`), sample input, PWA files and engine tests (JS + TS) |
| `python_webapp/` | Python webapp: stdlib HTTP server (`app.py`), Python engine port (`engine.py`), CLI (`cli.py`), UI in `static/`, unittest suite |
| `android/` | WebView APK wrapper (Gradle project) around the standalone tool, built in CI |
| `docs/screenshots/` | App screenshots used in this README |
| `scripts/` | Brand asset generation (`build_brand_assets.py`) |
| `launch.sh` | Convenience launcher for the webapp / static server |

The UI is also an installable PWA (`manifest.webmanifest` + `sw.js`), deployed
to GitHub Pages on every push.

## Tests

```bash
node debug/test-engine.js                            # 74 checks
node --experimental-strip-types debug/test-engine.ts  # 74 checks
cd python_webapp && python3 -m unittest discover -s tests  # 12 tests
```

Requires Python 3.10+ and Node 22.6+ (for `--experimental-strip-types`).

## Deployment

- **Pages** (`pages.yml`): deploys `debug/` to GitHub Pages.
- **Android APK** (`android.yml`): builds the WebView APK on changes under `android/` or `debug/index.html`; the APK is published on the GitHub release.
- **CI** (`ci.yml`): runs the JS, TS and Python test suites.

## Branding

All icons (PWA icons, favicon, UI marks and Android launcher foregrounds) are
generated from the logo files with `ffmpeg`:

```bash
python3 scripts/build_brand_assets.py --lockup path/to/lockup.png --mark path/to/mark.png
```

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Licensed under [MIT](LICENSE).
