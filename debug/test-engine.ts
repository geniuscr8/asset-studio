/* TypeScript engine tests for debug/index.html
 * Run with: node --experimental-strip-types debug/test-engine.ts
 * (Node 26+; no dependencies required. This strips types but does not type-check.)
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

type LogFn = (msg: string, isError?: boolean) => void;

type RecordItem = {
  local: string;
  mime: string;
  size: number;
  original: string;
  kind: 'css' | 'js' | 'img' | 'font' | 'other';
};

type CollectItem = {
  kind: 'css' | 'js';
  mime: string;
  ext: string;
  content: string;
  hint: string | null;
  index: number;
  label: string;
};

type RewriterOptions = {
  extractCss?: boolean;
  extractJs?: boolean;
  extractSvg?: boolean;
  extractData?: boolean;
  hashNames?: boolean;
};

type Engine = {
  AssetRewriter: new (htmlText: string, opts?: RewriterOptions) => {
    files: Map<string, Uint8Array>;
    records: RecordItem[];
    textAssets: string[];
    baseRemoved: boolean;
    cspRemoved: boolean;
    htmlText: string;
    run(): Promise<string>;
    collectInline(): CollectItem[];
  };
  findDataUris(text: string, markup: boolean): Array<{ start: number; end: number }>;
  decodeDataUri(uri: string): { ok: boolean; mime?: string; bytes?: Uint8Array };
  relativeTo(fromFile: string, target: string): string;
  buildPreviewHtml(html: string, files: Map<string, Uint8Array>): string;
  mimeFromExt(ext: string): string;
  kindOfMime(mime: string): string;
  bytesToBase64(bytes: Uint8Array): string;
  base64ToBytes(b64: string): Uint8Array;
  auditRecords(records: RecordItem[], files: Map<string, Uint8Array>): {
    assets: number;
    totalBytes: number;
    outputBytes: number;
    byKind: Record<string, { count: number; bytes: number }>;
    largest: Array<{ local: string; size: number; kind?: string }>;
  };
};

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const html = fs.readFileSync(path.join(__dirname, 'index.html'), 'utf8');

/* ---- extract the engine section and evaluate it ---- */
const startMarker = '// ==ENGINE_START==';
const endMarker = '// ==ENGINE_END==';
const start = html.indexOf(startMarker);
const end = html.indexOf(endMarker);
if (start < 0 || end < start) {
  console.error('Engine markers not found in index.html');
  process.exit(1);
}
const engineCode = html.slice(start, end);

const factory = new Function('log', engineCode + '\nreturn {' +
  'AssetRewriter: AssetRewriter, findDataUris: findDataUris, decodeDataUri: decodeDataUri,' +
  'relativeTo: relativeTo, buildPreviewHtml: buildPreviewHtml, mimeFromExt: mimeFromExt,' +
  'kindOfMime: kindOfMime, bytesToBase64: bytesToBase64, base64ToBytes: base64ToBytes,' +
  'auditRecords: auditRecords' +
  '};') as (log: LogFn) => Engine;
const E = factory(() => {});

/* ---- syntax-check the whole inline UI script too ---- */
const scriptMatch = html.match(/<script>([\s\S]*?)<\/script>/);
if (!scriptMatch) {
  console.error('Main inline script not found');
  process.exit(1);
}
new Function(scriptMatch[1]); // parses; does not execute

let failures = 0;
let checks = 0;

function eq(actual: unknown, expected: unknown, label: string): void {
  checks++;
  if (actual !== expected) {
    failures++;
    console.error('FAIL ' + label + '\n  expected: ' + String(expected) + '\n  actual:   ' + String(actual));
  }
}

function ok(cond: unknown, label: string): void {
  checks++;
  if (!cond) {
    failures++;
    console.error('FAIL ' + label);
  }
}

const TD = new TextDecoder();

/* ============================================================
   findDataUris
   ============================================================ */
(function testFindDataUris(): void {
  const text = '<img src="data:image/png;base64,AAAA">';
  const found = E.findDataUris(text, true);
  eq(found.length, 1, 'plain base64 data URI in HTML attr is found');
  eq(text.slice(found[0].start, found[0].end), 'data:image/png;base64,AAAA', 'exact range for HTML attr URI');

  const css = 'url("data:image/svg+xml,%3Csvg xmlns=\'http://www.w3.org/2000/svg\' width=\'10\'/%3E")';
  const found2 = E.findDataUris(css, false);
  eq(found2.length, 1, 'quoted CSS data URI found');
  eq(css.slice(found2[0].start, found2[0].end),
    'data:image/svg+xml,%3Csvg xmlns=\'http://www.w3.org/2000/svg\' width=\'10\'/%3E',
    'quoted CSS data URI keeps single quotes and spaces');

  const minified = 'var cfg = {data:foo,bar:baz};';
  const found3 = E.findDataUris(minified, false);
  eq(found3.length, 1, 'object literal is scanned');
  ok(!E.decodeDataUri(minified.slice(found3[0].start, found3[0].end)).ok,
    'object literal rejected by decoder');

  const prose = '<p>It\'s fine.</p><img src="data:image/gif;base64,BBBB">';
  const found4 = E.findDataUris(prose, true);
  eq(found4.length, 1, 'prose apostrophe does not swallow the next data URI');
  eq(prose.slice(found4[0].start, found4[0].end), 'data:image/gif;base64,BBBB', 'attr URI intact');

  const srcset = 'srcset="data:image/png;base64,AAAA 1x, data:image/png;base64,BBBB 2x"';
  const found5 = E.findDataUris(srcset, true);
  eq(found5.length, 2, 'two base64 URIs in srcset');
  eq(srcset.slice(found5[0].start, found5[0].end), 'data:image/png;base64,AAAA',
    'srcset URI stops at the descriptor');
})();

/* ============================================================
   decodeDataUri
   ============================================================ */
(function testDecodeDataUri(): void {
  const d = E.decodeDataUri('data:text/plain;base64,SGVsbG8=');
  ok(d.ok, 'base64 data URI decodes');
  eq(TD.decode(d.bytes), 'Hello', 'base64 payload = Hello');

  const d2 = E.decodeDataUri('data:text/plain,100%25%20ok');
  ok(d2.ok, 'percent-encoded payload decodes');
  eq(TD.decode(d2.bytes), '100% ok', 'percent-decoded content');

  const d3 = E.decodeDataUri('data:text/plain,100% broken');
  ok(d3.ok, 'malformed percent-encoding falls back to raw');
  eq(TD.decode(d3.bytes), '100% broken', 'raw fallback content');

  const d4 = E.decodeDataUri('data:image/gif;base64,-_8=');
  ok(d4.ok, 'URL-safe base64 accepted');

  const d5 = E.decodeDataUri('data:image/gif;base64,R0lGODlhAQABAIAAAAUEBAAAACwAAAAAAQABAAACAkQBADs=)');
  ok(d5.ok, 'trailing ) from url(...) tolerated');

  ok(!E.decodeDataUri('data:foo,bar').ok, 'mime without subtype rejected');
  ok(!E.decodeDataUri('data:text/plain,').ok, 'empty payload rejected');
})();

/* ============================================================
   relativeTo / mime helpers
   ============================================================ */
(function testHelpers(): void {
  eq(E.relativeTo('index.html', 'assets/x.png'), 'assets/x.png', 'root -> asset');
  eq(E.relativeTo('assets/style.css', 'assets/x.png'), 'x.png', 'asset -> sibling asset');
  eq(E.relativeTo('assets/sub/a.css', 'assets/x.png'), '../x.png', 'subdir -> asset');
  eq(E.relativeTo('assets/a.css', 'index.html'), '../index.html', 'asset -> root');

  eq(E.mimeFromExt('.woff2'), 'font/woff2', 'woff2 mime');
  eq(E.kindOfMime('application/font-woff'), 'font', 'legacy font mime classified as font');
  eq(E.kindOfMime('text/css'), 'css', 'css classified');
  eq(E.kindOfMime('image/svg+xml'), 'img', 'svg classified as image');
})();

/* ============================================================
   collectInline (separate CSS / JS extraction)
   ============================================================ */
(function testCollectInline(): void {
  const sample = [
    '<html><head>',
    '<style id="a">body{color:red}</style>',
    '<css>.x{color:blue}</css>',
    '<script id="b">console.log(1)</script>',
    '<script src="ext.js">ignored</script>',
    '<script type="application/ld+json">{"a":1}</script>',
    '</head></html>'
  ].join('');
  const rw = new E.AssetRewriter(sample, { extractCss: true, extractJs: true, extractSvg: false });
  const items = rw.collectInline();
  eq(items.length, 3, 'collectInline finds style+css+script only');
  eq(items[0].kind, 'css', 'first is css');
  eq(items[0].label, '<style>', 'style label');
  eq(items[1].kind, 'css', 'second is css from <css> tag');
  eq(items[1].label, '<css>', 'css tag label');
  eq(items[2].kind, 'js', 'third is js');
  ok(items[2].content.indexOf('console.log(1)') >= 0, 'js content captured');

  const cssOnly = new E.AssetRewriter(sample, { extractCss: true, extractJs: false, extractSvg: false }).collectInline();
  eq(cssOnly.length, 2, 'css-only mode returns only css');
  ok(cssOnly.every((x) => x.kind === 'css'), 'css-only kinds');

  const jsOnly = new E.AssetRewriter(sample, { extractCss: false, extractJs: true, extractSvg: false }).collectInline();
  eq(jsOnly.length, 1, 'js-only mode returns only js');
  eq(jsOnly[0].kind, 'js', 'js-only kind');
})();

/* ============================================================
   extractData option
   ============================================================ */
(async function testExtractDataOption(): Promise<void> {
  const input = '<html><head><style>.x{background:url("data:image/gif;base64,R0lGODlhAQABAIAAAAUEBAAAACwAAAAAAQABAAACAkQBADs=")}</style></head><body></body></html>';
  const rwOff = new E.AssetRewriter(input, { extractData: false });
  await rwOff.run();
  let cssOff = '';
  rwOff.files.forEach((b, rel) => { if (/\.css$/.test(rel)) cssOff = TD.decode(b); });
  ok(cssOff.indexOf('data:image/gif;base64,') >= 0, 'data URI kept inside extracted CSS when extractData is false');
  ok(rwOff.records.filter((r) => r.kind === 'img').length === 0, 'no image asset extracted when extractData is false');

  const rwOn = new E.AssetRewriter(input, { extractData: true });
  const outOn = await rwOn.run();
  ok(outOn.indexOf('data:image/gif;base64,') === -1, 'data URI extracted when extractData is true');
})();

/* ============================================================
   hashNames option
   ============================================================ */
(async function testHashNames(): Promise<void> {
  const input = '<html><head><style>.a{color:red}</style></head>' +
    '<body><img src="data:image/gif;base64,R0lGODlhAQABAIAAAAUEBAAAACwAAAAAAQABAAACAkQBADs="></body></html>';
  const rw = new E.AssetRewriter(input, { hashNames: true });
  await rw.run();
  const names: string[] = [];
  rw.files.forEach((_b, rel) => { if (rel !== 'index.html') names.push(rel); });
  ok(names.length >= 2, 'hashNames produced assets');
  names.forEach((n) => {
    ok(/^assets\/[^/]+\.[0-9a-f]{8}\.[a-z0-9]+$/.test(n), 'hashed name format: ' + n);
  });
})();

/* ============================================================
   fuzz the data URI scanner (must never throw, ranges must be sane)
   ============================================================ */
(function testFuzzScanner(): void {
  const alphabet = 'data:image/png;base64,ABCabc012+/=\'"`()<> \n%';
  let seed = 42;
  function rnd(): number { seed = (seed * 1103515245 + 12345) & 0x7fffffff; return seed; }
  for (let iter = 0; iter < 300; iter++) {
    const len = rnd() % 120;
    let str = '';
    for (let i = 0; i < len; i++) str += alphabet[rnd() % alphabet.length];
    const found = E.findDataUris(str, iter % 2 === 0);
    let prevEnd = -1;
    for (const m of found) {
      if (!(m.start >= prevEnd && m.end >= m.start && m.end <= str.length)) {
        ok(false, 'fuzz range invalid at iter ' + iter);
        return;
      }
      prevEnd = m.end;
      E.decodeDataUri(str.slice(m.start, m.end));
    }
  }
  ok(true, 'fuzz: 300 random inputs scanned without throwing');
})();

/* ============================================================
   plugin hooks
   ============================================================ */
(async function testPlugins(): Promise<void> {
  type Plugin = (text: string, ctx: { phase: string }) => string | void;
  const RW = E.AssetRewriter as unknown as { plugins: Plugin[] };
  const rw = new E.AssetRewriter('<html><body><!-- marker --><p>x</p></body></html>', {});
  RW.plugins = [(text, ctx) => {
    if (ctx.phase === 'html') return text.replace('<!-- marker -->', '<!-- stamped -->');
    return text;
  }];
  let out = '';
  try { out = await rw.run(); } finally { RW.plugins = []; }
  ok(out.indexOf('<!-- stamped -->') >= 0, 'plugin can transform the HTML output');
  ok(out.indexOf('<!-- marker -->') === -1, 'plugin replacement applied');
})();

/* ============================================================
   audit
   ============================================================ */
(function testAudit(): void {
  const records: RecordItem[] = [
    { local: 'assets/a.css', mime: 'text/css', size: 10, original: '', kind: 'css' },
    { local: 'assets/b.js', mime: 'application/javascript', size: 20, original: '', kind: 'js' },
    { local: 'assets/c.png', mime: 'image/png', size: 5, original: '', kind: 'img' }
  ];
  const files = new Map<string, Uint8Array>([
    ['assets/a.css', new Uint8Array(10)],
    ['assets/b.js', new Uint8Array(20)],
    ['assets/c.png', new Uint8Array(5)]
  ]);
  const a = E.auditRecords(records, files);
  eq(a.assets, 3, 'audit counts assets');
  eq(a.totalBytes, 35, 'audit totals bytes');
  eq(a.byKind.css.count, 1, 'audit groups by kind');
  eq(a.largest[0].local, 'assets/b.js', 'audit sorts largest first');
})();

/* ============================================================
   AssetRewriter end-to-end
   ============================================================ */
(async function testRewriter(): Promise<void> {
  const inputHtml = [
    '<!DOCTYPE html><html><head>',
    '<base href="https://example.com/app/">',
    '<meta http-equiv="Content-Security-Policy" content="default-src \'self\'">',
    '<style>.hero{background:url("data:image/svg+xml,%3Csvg xmlns=\'http://www.w3.org/2000/svg\' width=\'10\'/%3E")}</style>',
    '<style data-keep>.kept{color:red}</style>',
    '<script>var iconMarkup = \'<svg width="4"><rect/></svg>\'; ' +
      'var pixel = \'data:image/gif;base64,R0lGODlhAQABAIAAAAUEBAAAACwAAAAAAQABAAACAkQBADs=\';</script>',
    '</head><body>',
    '<svg id="logo" aria-label="Logo"><circle r="4"/></svg>',
    '<img id="pixel" src="data:image/gif;base64,R0lGODlhAQABAIAAAAUEBAAAACwAAAAAAQABAAACAkQBADs=">',
    '</body></html>'
  ].join('\n');

  const rw = new E.AssetRewriter(inputHtml, {});
  const out = await rw.run();

  ok(out.indexOf('<base') === -1, 'base tag removed');
  eq(rw.baseRemoved, true, 'baseRemoved flag set');
  ok(out.indexOf('Content-Security-Policy') === -1, 'CSP meta removed');
  eq(rw.cspRemoved, true, 'cspRemoved flag set');

  ok(/<link rel="stylesheet" href="assets\/[^"]+\.css">/.test(out),
    'inline style extracted to a link');
  ok(out.indexOf('<style data-keep>.kept{color:red}</style>') >= 0,
    'data-keep style preserved');

  ok(out.indexOf('<img src="assets/logo.svg" alt="Logo">') >= 0,
    'inline SVG extracted and replaced with img+alt');
  ok(/<script src="assets\/[^"]+\.js"><\/script>/.test(out),
    'inline script extracted');

  // gif dedupe: identical bytes in HTML and JS -> one file, one record
  const gifRecords = rw.records.filter((r) => r.mime === 'image/gif');
  eq(gifRecords.length, 1, 'gif recorded once (content dedupe)');
  ok(out.indexOf('src="assets/' + gifRecords[0].local.split('/')[1] + '"') >= 0,
    'HTML img points at the gif asset');

  // CSS file: references are relative to assets/
  const cssRec = rw.records.find((r) => r.kind === 'css');
  const css = TD.decode(rw.files.get(cssRec!.local));
  ok(css.indexOf('assets/') === -1, 'CSS has no assets/ prefix');
  ok(/url\("[^"]+\.svg"\)/.test(css), 'CSS svg data URI rewritten to a local file');

  // JS file: SVG string untouched, gif reference relative
  const jsRec = rw.records.find((r) => r.kind === 'js');
  const js = TD.decode(rw.files.get(jsRec!.local));
  ok(js.indexOf('<svg width="4"><rect/></svg>') >= 0,
    'inline SVG inside a JS string is NOT rewritten');
  ok(js.indexOf("'pixel.gif'") >= 0, 'JS gif data URI rewritten relative to assets/');

  ok(rw.files.has('index.html'), 'index.html written to output');

  /* ---- preview ---- */
  const preview = E.buildPreviewHtml(out, rw.files);
  ok(preview.indexOf('data:text/css') >= 0, 'preview embeds CSS as a data URI');
  ok(preview.indexOf('src="assets/') === -1, 'preview has no raw asset references');
  ok(preview.indexOf('data:image/gif;base64') >= 0, 'preview inlines the gif');
  ok(preview.indexOf('<script>') >= 0, 'preview inlines the script tag');
  ok(preview.indexOf('<svg width="4"><rect/></svg>') >= 0,
    'preview keeps the JS svg string');

  // nested resolution: the CSS data URI must itself contain the inlined SVG
  const cssData = preview.match(/data:text\/css;charset=utf-8;base64,([A-Za-z0-9+/=]+)/);
  ok(!!cssData, 'CSS data URI found in preview');
  if (cssData) {
    const cssDecoded = Buffer.from(cssData[1], 'base64').toString('utf8');
    ok(cssDecoded.indexOf('data:image/svg+xml') >= 0,
      'nested svg inlined inside CSS before embedding');
  }

  process.exitCode = failures ? 1 : 0;
  console.log((checks - failures) + '/' + checks + ' checks passed' +
    (failures ? ' - ' + failures + ' FAILED' : ''));
})().catch((err: unknown) => {
  console.error(err);
  process.exit(1);
});
