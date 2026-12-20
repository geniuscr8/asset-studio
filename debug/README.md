# Apple Card Asset Studio — debugged & improved

A 100% client-side tool that takes an HTML file, extracts its embedded assets
(data URIs, inline `<style>`, `<script>`, `<svg>`) into an `assets/` folder,
rewrites the references, previews the result and lets you download the whole
site as a zip.

## Files

| File | Purpose |
|---|---|
| `index.html` | The improved studio (open it in a browser) |
| `sample-card.html` | Demo input exercising every feature (base tag, CSP, data URIs, inline SVG, inline script) |
| `test-engine.js` | Node test harness: `node debug/test-engine.js` (currently 50/50 checks) |

The engine inside `index.html` is delimited by `// ==ENGINE_START==` /
`// ==ENGINE_END==`; the test harness extracts and tests exactly that code, so
the shipped file and the tested code can never drift apart.

## Bugs found in the original

1. **The data-URI regex never matched the most common form.** The header
   pattern required `key=value` parameters, so `data:image/png;base64,...`
   (plain `;base64`, no `=`) was silently ignored.
2. **Quoted payloads were truncated.** The payload pattern excluded `'` and
   `"`, so percent-encoded SVGs containing quotes
   (`data:image/svg+xml,%3Csvg xmlns='...'`) broke. Replaced the regex with a
   small context-aware scanner that tracks quote state.
3. **Markup passes corrupted JS.** Inline `<svg>` (and `<style>`/`<script>`)
   were rewritten with regexes over the *whole* document, including script
   strings, so code like `el.innerHTML = '<svg>…</svg>'` was rewritten into an
   `<img>` inside the JS. Scripts and styles are now extracted first, and SVG
   extraction only ever sees remaining markup.
4. **Broken relative paths.** CSS/JS moved into `assets/` still referenced
   `assets/img.png`, which resolves to `assets/assets/img.png` from inside
   `assets/`. References created while rewriting a file are now relative to
   that file’s own location.
5. **Preview lost nested references.** A CSS file embedded as a `data:` URL
   loses its base URL, so fonts/images inside it failed in the iframe. The
   preview now resolves references *inside* text assets recursively before
   embedding them.
6. **Duplicate gallery/manifest entries.** Hash dedupe returned an existing
   path but callers still recorded the asset again. Records are now deduped by
   output path.
7. **`removeBase()` could miss on a second call.** It used a global regex with
   `test()`, which advances `lastIndex`. Now uses a non-global test.
8. **Fragile data-URI decoding.** Malformed `%`-encoding aborted decoding,
   URL-safe base64 (`-_`) failed, and a trailing `)` from
   `url(data:...)` broke `atob`. All handled now.
9. **False positives.** Minified object literals like `{data:foo,bar:baz}`
   were treated as data URIs. The decoder now requires a real `type/subtype`
   MIME and the scanner checks word boundaries.
10. **Font detection missed common MIMEs** (`application/font-woff`,
    `application/x-font-ttf`, …). Centralized in `kindOfMime()` with an
    extended MIME/extension table.
11. **`String.fromCharCode.apply` on 32k chunks** could blow the stack on some
    engines; replaced with an explicit loop.
12. **Hardcoded zip name** (`applecard_site.zip`); now derived from the input
    file name.
13. **Dead end when JSZip fails to load** (offline): the button did nothing.
    It now falls back to downloading the rewritten `index.html`.

## Improvements added

- **Separate CSS/JS extraction:** `Extract CSS only` targets `<style>` and `<css>` blocks; `Extract JS only` targets inline `<script>` blocks (skips external `src`, JSON-LD, and `data-keep`). Each mode produces per-block files plus a `combined.css`/`combined.js`, and the kind-specific download button gives the combined file directly (or a zip/concat in full mode).
- **Redesigned UI/UX:** clear 3-step workspace, accessible drop zone/file metadata, explicit action buttons, summary stats, empty states, and responsive layout.
- **Asset management:** filter/search by name, filter by type (CSS/JS/images/fonts/other), per-asset download, download rewritten HTML, download CSS/JS separately, copy manifest/report, reset workspace.
- **Options:** SVG extraction can be toggled independently of CSS/JS; optional content-hashed filenames (`name.<hash>.ext`).
- **Broken-reference report:** the manifest lists local references (HTML/CSS/SVG/srcset) whose target is missing from the archive.
- **Keyboard shortcuts:** `Ctrl/⌘+O` open, `Ctrl/⌘+Enter` run, `/` focus filter, `Esc` clear filters.
- **Device preview sizes:** mobile (375px), tablet (768px) and desktop toggles for the preview iframe.
- **Paste HTML input:** use pasted markup as the source file, no upload needed.
- **Diff view:** collapsible original → rewritten line diff with change counts.
- **Asset inspector:** click a tile to preview an asset (image or text), see its origin/size, copy text or download it.
- **UI batch mode:** load multiple HTML files at once; each page is extracted into its own folder in the output ZIP.
- **Plugin hooks:** `AssetRewriter.plugins` (browser/Node) lets you register `fn(text, {phase, rewriter})` transforms for the HTML and text assets.
- **Audit section:** the manifest reports asset counts/bytes per kind, output size and the largest assets.
- **Session persistence:** options and the last input are kept in `localStorage` and can be restored from the input panel (nothing leaves the device).
- **PWA:** installable from GitHub Pages via `manifest.webmanifest` + `sw.js` (offline shell, network-first pages); icons generated by `scripts/make_icons.py`.
- **Android APK:** a WebView wrapper lives in `android/` - `triggerDownload` routes blob exports to the native bridge (`AndroidBridge.saveBase64`) so files land in the device's Download folder.
- **Progress bar & toasts:** indeterminate progress while working, and toast feedback for actions.
- **GitHub Pro editor theme + dark/light toggle:** the UI follows the GitHub Pro palette (monospace accents, editor grid, code-block log) with a persisted theme switch, subtle motion (panel rise, staggered tiles, button shine, count pop) and multi-colored Font Awesome icons. Motion is disabled under `prefers-reduced-motion`.
- **Escape hatch:** add `data-keep` to any `<style>`, `<script>` or `<svg>` to
  leave it untouched.
- **Keyboard accessible** drop zone and gallery tiles (`Enter`/`Space`).
- **Per-asset download:** click any asset tile to download that single file.
- **Manifest** now lists archive contents, assets, removed `<base>`/CSP, and
  external `http(s)` references that were left untouched (not bundled).
- **Preserved attributes:** `id` and `media` survive extraction.
- **Better filenames:** the nearest preceding `id`/`name`/`alt`/`class` is used
  as the asset name hint (the original used the first one in a 250-char window,
  which produced wrong names like `Logo.gif` for a neighbouring element).
- **Log capped** at 200 lines; error paths still always log.
- **Backtick template literals** are tracked by the scanner.
- **Preview scripts are inlined** instead of loaded via `data:` URLs (some
  browsers block `data:` module scripts).
- Extended MIME map (json, xml, avif, eot, media, pdf, webmanifest…).

## Known limitations (regex-based HTML processing)

- A literal `</script>` inside a JS string still ends the script early (the
  HTML spec has the same rule, but browser parsers handle it via escaping).
- `document.write` in extracted scripts changes behaviour once externalized.
- `srcset` with multiple data URIs is only partially handled.
- External `http(s)` assets are never downloaded; they are listed in the
  manifest instead.
- Scripts in the preview iframe run with the page's origin
  (`sandbox="allow-same-origin allow-scripts"`); only preview HTML you trust.
