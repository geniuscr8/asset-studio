#!/usr/bin/env node
/* Engine tests for debug/index.html - run with: node debug/test-engine.js */
'use strict';

var fs = require('fs');
var path = require('path');

var html = fs.readFileSync(path.join(__dirname, 'index.html'), 'utf8');

/* ---- extract the engine section and evaluate it ---- */
var startMarker = '// ==ENGINE_START==';
var endMarker = '// ==ENGINE_END==';
var start = html.indexOf(startMarker);
var end = html.indexOf(endMarker);
if (start < 0 || end < start) {
  console.error('Engine markers not found in index.html');
  process.exit(1);
}
var engineCode = html.slice(start, end);

var factory = new Function('log', engineCode + '\nreturn {' +
  'AssetRewriter: AssetRewriter, findDataUris: findDataUris, decodeDataUri: decodeDataUri,' +
  'relativeTo: relativeTo, buildPreviewHtml: buildPreviewHtml, mimeFromExt: mimeFromExt,' +
  'kindOfMime: kindOfMime, bytesToBase64: bytesToBase64, base64ToBytes: base64ToBytes,' +
  'auditRecords: auditRecords' +
  '};');
var E = factory(function () {});

/* ---- syntax-check the whole inline UI script too ---- */
var scriptMatch = html.match(/<script>([\s\S]*?)<\/script>/);
if (!scriptMatch) {
  console.error('Main inline script not found');
  process.exit(1);
}
new Function(scriptMatch[1]); // parses; does not execute

var failures = 0;
var checks = 0;

function eq(actual, expected, label) {
  checks++;
  if (actual !== expected) {
    failures++;
    console.error('FAIL ' + label + '\n  expected: ' + expected + '\n  actual:   ' + actual);
  }
}

function ok(cond, label) {
  checks++;
  if (!cond) {
    failures++;
    console.error('FAIL ' + label);
  }
}

/* ============================================================
   findDataUris
   ============================================================ */
(function testFindDataUris() {
  var text = '<img src="data:image/png;base64,AAAA">';
  var found = E.findDataUris(text, true);
  eq(found.length, 1, 'plain base64 data URI in HTML attr is found');
  eq(text.slice(found[0].start, found[0].end), 'data:image/png;base64,AAAA', 'exact range for HTML attr URI');

  var css = 'url("data:image/svg+xml,%3Csvg xmlns=\'http://www.w3.org/2000/svg\' width=\'10\'/%3E")';
  var found2 = E.findDataUris(css, false);
  eq(found2.length, 1, 'quoted CSS data URI found');
  eq(css.slice(found2[0].start, found2[0].end),
    'data:image/svg+xml,%3Csvg xmlns=\'http://www.w3.org/2000/svg\' width=\'10\'/%3E',
    'quoted CSS data URI keeps single quotes and spaces');

  var minified = 'var cfg = {data:foo,bar:baz};';
  var found3 = E.findDataUris(minified, false);
  eq(found3.length, 1, 'object literal is scanned');
  ok(!E.decodeDataUri(minified.slice(found3[0].start, found3[0].end)).ok,
    'object literal rejected by decoder');

  var prose = '<p>It\'s fine.</p><img src="data:image/gif;base64,BBBB">';
  var found4 = E.findDataUris(prose, true);
  eq(found4.length, 1, 'prose apostrophe does not swallow the next data URI');
  eq(prose.slice(found4[0].start, found4[0].end), 'data:image/gif;base64,BBBB', 'attr URI intact');

  var srcset = 'srcset="data:image/png;base64,AAAA 1x, data:image/png;base64,BBBB 2x"';
  var found5 = E.findDataUris(srcset, true);
  eq(found5.length, 2, 'two base64 URIs in srcset');
  eq(srcset.slice(found5[0].start, found5[0].end), 'data:image/png;base64,AAAA',
    'srcset URI stops at the descriptor');
})();

/* ============================================================
   decodeDataUri
   ============================================================ */
(function testDecodeDataUri() {
  var d = E.decodeDataUri('data:text/plain;base64,SGVsbG8=');
  ok(d.ok, 'base64 data URI decodes');
  eq(new TextDecoder().decode(d.bytes), 'Hello', 'base64 payload = Hello');

  var d2 = E.decodeDataUri('data:text/plain,100%25%20ok');
  ok(d2.ok, 'percent-encoded payload decodes');
  eq(new TextDecoder().decode(d2.bytes), '100% ok', 'percent-decoded content');

  var d3 = E.decodeDataUri('data:text/plain,100% broken');
  ok(d3.ok, 'malformed percent-encoding falls back to raw');
  eq(new TextDecoder().decode(d3.bytes), '100% broken', 'raw fallback content');

  var d4 = E.decodeDataUri('data:image/gif;base64,-_8=');
  ok(d4.ok, 'URL-safe base64 accepted');

  var d5 = E.decodeDataUri('data:image/gif;base64,R0lGODlhAQABAIAAAAUEBAAAACwAAAAAAQABAAACAkQBADs=)');
  ok(d5.ok, 'trailing ) from url(...) tolerated');

  ok(!E.decodeDataUri('data:foo,bar').ok, 'mime without subtype rejected');
  ok(!E.decodeDataUri('data:text/plain,').ok, 'empty payload rejected');
})();

/* ============================================================
   relativeTo / mime helpers
   ============================================================ */
(function testHelpers() {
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
(function testCollectInline() {
  var sample = [
    '<html><head>',
    '<style id="a">body{color:red}</style>',
    '<css>.x{color:blue}</css>',
    '<script id="b">console.log(1)</script>',
    '<script src="ext.js">ignored</script>',
    '<script type="application/ld+json">{"a":1}</script>',
    '</head></html>'
  ].join('');
  var rw = new E.AssetRewriter(sample, { extractCss: true, extractJs: true, extractSvg: false });
  var items = rw.collectInline();
  eq(items.length, 3, 'collectInline finds style+css+script only');
  eq(items[0].kind, 'css', 'first is css');
  eq(items[0].label, '<style>', 'style label');
  eq(items[1].kind, 'css', 'second is css from <css> tag');
  eq(items[1].label, '<css>', 'css tag label');
  eq(items[2].kind, 'js', 'third is js');
  ok(items[2].content.indexOf('console.log(1)') >= 0, 'js content captured');

  var cssOnly = new E.AssetRewriter(sample, { extractCss: true, extractJs: false, extractSvg: false }).collectInline();
  eq(cssOnly.length, 2, 'css-only mode returns only css');
  ok(cssOnly.every(function (x) { return x.kind === 'css'; }), 'css-only kinds');

  var jsOnly = new E.AssetRewriter(sample, { extractCss: false, extractJs: true, extractSvg: false }).collectInline();
  eq(jsOnly.length, 1, 'js-only mode returns only js');
  eq(jsOnly[0].kind, 'js', 'js-only kind');
})();

/* ============================================================
   extractData option
   ============================================================ */
(async function testExtractDataOption() {
  var input = '<html><head><style>.x{background:url("data:image/gif;base64,R0lGODlhAQABAIAAAAUEBAAAACwAAAAAAQABAAACAkQBADs=")}</style></head><body></body></html>';
  var rwOff = new E.AssetRewriter(input, { extractData: false });
  var outOff = await rwOff.run();
  // CSS is still extracted to a file, but the data URI inside it must NOT be split into a separate asset
  var cssOff = '';
  rwOff.files.forEach(function (b, rel) { if (/\.css$/.test(rel)) cssOff = new TextDecoder().decode(b); });
  ok(cssOff.indexOf('data:image/gif;base64,') >= 0, 'data URI kept inside extracted CSS when extractData is false');
  ok(rwOff.records.filter(function(r){ return r.kind === 'img'; }).length === 0, 'no image asset extracted when extractData is false');
  var rwOn = new E.AssetRewriter(input, { extractData: true });
  var outOn = await rwOn.run();
  ok(outOn.indexOf('data:image/gif;base64,') === -1, 'data URI extracted when extractData is true');
})();

/* ============================================================
   hashNames option
   ============================================================ */
(async function testHashNames() {
  var input = '<html><head><style>.a{color:red}</style></head>' +
    '<body><img src="data:image/gif;base64,R0lGODlhAQABAIAAAAUEBAAAACwAAAAAAQABAAACAkQBADs="></body></html>';
  var rw = new E.AssetRewriter(input, { hashNames: true });
  await rw.run();
  var names = [];
  rw.files.forEach(function (b, rel) { if (rel !== 'index.html') names.push(rel); });
  ok(names.length >= 2, 'hashNames produced assets');
  names.forEach(function (n) {
    ok(/^assets\/[^/]+\.[0-9a-f]{8}\.[a-z0-9]+$/.test(n), 'hashed name format: ' + n);
  });
})();

/* ============================================================
   fuzz the data URI scanner (must never throw, ranges must be sane)
   ============================================================ */
(function testFuzzScanner() {
  var alphabet = 'data:image/png;base64,ABCabc012+/=\'"`()<> \n%';
  var seed = 42;
  function rnd() { seed = (seed * 1103515245 + 12345) & 0x7fffffff; return seed; }
  for (var iter = 0; iter < 300; iter++) {
    var len = rnd() % 120;
    var str = '';
    for (var i = 0; i < len; i++) str += alphabet[rnd() % alphabet.length];
    var found = E.findDataUris(str, iter % 2 === 0);
    var prevEnd = -1;
    for (var j = 0; j < found.length; j++) {
      var m = found[j];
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
(async function testPlugins() {
  var rw = new E.AssetRewriter('<html><body><!-- marker --><p>x</p></body></html>', {});
  E.AssetRewriter.plugins = [function (text, ctx) {
    if (ctx.phase === 'html') return text.replace('<!-- marker -->', '<!-- stamped -->');
    return text;
  }];
  var out;
  try { out = await rw.run(); } finally { E.AssetRewriter.plugins = []; }
  ok(out.indexOf('<!-- stamped -->') >= 0, 'plugin can transform the HTML output');
  ok(out.indexOf('<!-- marker -->') === -1, 'plugin replacement applied');
})();

/* ============================================================
   audit
   ============================================================ */
(function testAudit() {
  var records = [
    { local: 'assets/a.css', size: 10, kind: 'css' },
    { local: 'assets/b.js', size: 20, kind: 'js' },
    { local: 'assets/c.png', size: 5, kind: 'img' }
  ];
  var files = new Map([
    ['assets/a.css', new Uint8Array(10)],
    ['assets/b.js', new Uint8Array(20)],
    ['assets/c.png', new Uint8Array(5)]
  ]);
  var a = E.auditRecords(records, files);
  eq(a.assets, 3, 'audit counts assets');
  eq(a.totalBytes, 35, 'audit totals bytes');
  eq(a.byKind.css.count, 1, 'audit groups by kind');
  eq(a.largest[0].local, 'assets/b.js', 'audit sorts largest first');
})();

/* ============================================================
   AssetRewriter end-to-end
   ============================================================ */
(async function testRewriter() {
  var inputHtml = [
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

  var rw = new E.AssetRewriter(inputHtml, {});
  var out = await rw.run();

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
  var gifRecords = rw.records.filter(function (r) { return r.mime === 'image/gif'; });
  eq(gifRecords.length, 1, 'gif recorded once (content dedupe)');
  ok(out.indexOf('src="assets/' + gifRecords[0].local.split('/')[1] + '"') >= 0,
    'HTML img points at the gif asset');

  // CSS file: references are relative to assets/
  var cssRec = rw.records.filter(function (r) { return r.kind === 'css'; })[0];
  var css = new TextDecoder().decode(rw.files.get(cssRec.local));
  ok(css.indexOf('assets/') === -1, 'CSS has no assets/ prefix');
  ok(/url\("[^"]+\.svg"\)/.test(css), 'CSS svg data URI rewritten to a local file');

  // JS file: SVG string untouched, gif reference relative
  var jsRec = rw.records.filter(function (r) { return r.kind === 'js'; })[0];
  var js = new TextDecoder().decode(rw.files.get(jsRec.local));
  ok(js.indexOf('<svg width="4"><rect/></svg>') >= 0,
    'inline SVG inside a JS string is NOT rewritten');
  ok(js.indexOf("'pixel.gif'") >= 0, 'JS gif data URI rewritten relative to assets/');

  ok(rw.files.has('index.html'), 'index.html written to output');

  /* ---- preview ---- */
  var preview = E.buildPreviewHtml(out, rw.files);
  ok(preview.indexOf('data:text/css') >= 0, 'preview embeds CSS as a data URI');
  ok(preview.indexOf('src="assets/') === -1, 'preview has no raw asset references');
  ok(preview.indexOf('data:image/gif;base64') >= 0, 'preview inlines the gif');
  ok(preview.indexOf('<script>') >= 0, 'preview inlines the script tag');
  ok(preview.indexOf('<svg width="4"><rect/></svg>') >= 0,
    'preview keeps the JS svg string');

  // nested resolution: the CSS data URI must itself contain the inlined SVG
  var cssData = preview.match(/data:text\/css;charset=utf-8;base64,([A-Za-z0-9+/=]+)/);
  ok(!!cssData, 'CSS data URI found in preview');
  if (cssData) {
    var cssDecoded = Buffer.from(cssData[1], 'base64').toString('utf8');
    ok(cssDecoded.indexOf('data:image/svg+xml') >= 0,
      'nested svg inlined inside CSS before embedding');
  }

  process.exitCode = failures ? 1 : 0;
  console.log((checks - failures) + '/' + checks + ' checks passed' +
    (failures ? ' - ' + failures + ' FAILED' : ''));
})().catch(function (err) {
  console.error(err);
  process.exit(1);
});
