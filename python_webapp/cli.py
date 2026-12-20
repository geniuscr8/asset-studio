#!/usr/bin/env python3
"""asset-studio - extract CSS, JS, SVG and data: URIs from HTML files."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from engine import (  # noqa: E402
    AssetRewriter, audit_summary, build_manifest, find_broken_refs,
    kind_of_mime, mime_from_ext, safe_filename,
)
from remote import fetch_remote_assets  # noqa: E402


def _read_input(src: str) -> tuple[str, str]:
    if src == '-':
        return 'stdin.html', sys.stdin.read()
    p = Path(src)
    return p.name, p.read_text(encoding='utf-8', errors='replace')


def _write_files(base: Path, files: dict[str, bytes]) -> int:
    total = 0
    for rel, data in files.items():
        target = base / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        total += len(data)
    return total


def _records_from_files(files: dict[str, bytes]) -> list[dict]:
    out = []
    for rel, data in files.items():
        dot = rel.rfind('.')
        ext = rel[dot:].lower() if dot >= 0 else ''
        kind = 'css' if ext == '.css' else 'js' if ext == '.js' else 'other'
        out.append({'local': rel, 'size': len(data), 'kind': kind})
    return out


def _collect_files(html_text: str, kind: str) -> dict[str, bytes]:
    rw = AssetRewriter(html_text, {
        'extractCss': kind == 'css',
        'extractJs': kind == 'js',
        'extractSvg': False,
        'extractData': False,
    })
    items = rw.collect_inline()
    files: dict[str, bytes] = {}
    combined: list[str] = []
    counters = {'css': 0, 'js': 0}
    for it in items:
        counters[it['kind']] += 1
        base = safe_filename(it['hint'] or (
            ('style_' if it['kind'] == 'css' else 'script_') + f"{counters[it['kind']]:03d}"
        ))
        rel = f"assets/{base}{it['ext']}"
        n = 1
        while rel in files:
            rel = f"assets/{base}_{n}{it['ext']}"
            n += 1
        data = it['content'].encode('utf-8')
        files[rel] = data
        combined.append(f"/* ===== {rel} ===== */\n{it['content']}")
    if items:
        cname = 'assets/combined.css' if kind == 'css' else 'assets/combined.js'
        files[cname] = ('\n\n'.join(combined)).encode('utf-8')
    return files


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog='asset-studio',
        description='Extract CSS, JS, SVG and data: URIs from HTML files.',
    )
    ap.add_argument('inputs', nargs='+', metavar='FILE', help="HTML file(s), or '-' for stdin")
    ap.add_argument('-o', '--out', help='output directory (default: <name>_assets next to the input)')
    ap.add_argument('--css-only', action='store_true', help='only extract CSS blocks (<style>/<css>)')
    ap.add_argument('--js-only', action='store_true', help='only extract JS blocks (<script>)')
    ap.add_argument('--no-css', action='store_true', help='skip CSS extraction')
    ap.add_argument('--no-js', action='store_true', help='skip JS extraction')
    ap.add_argument('--no-svg', action='store_true', help='skip inline SVG extraction')
    ap.add_argument('--no-data', action='store_true', help='skip data: URI extraction')
    ap.add_argument('--hash-names', action='store_true', help='content-hashed asset filenames')
    ap.add_argument('--fetch-remote', action='store_true', help='download external http(s) assets and rewrite them (CLI only)')
    ap.add_argument('--audit', action='store_true', help='print an asset size/kind audit')
    ap.add_argument('--no-manifest', action='store_true', help='do not write manifest.txt')
    ap.add_argument('--json', action='store_true', help='machine-readable summary on stdout')
    ap.add_argument('--quiet', action='store_true', help='no human-readable output')
    return ap


def main(argv: list[str] | None = None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    if args.css_only and args.js_only:
        ap.error('--css-only and --js-only are mutually exclusive')

    results: list[dict] = []
    failed = False

    for src in args.inputs:
        try:
            name, html_text = _read_input(src)
        except OSError as e:
            results.append({'source': src, 'ok': False, 'error': str(e)})
            failed = True
            continue

        stem = Path(name).stem or 'site'
        if args.out:
            out_dir = Path(args.out) if len(args.inputs) == 1 else Path(args.out) / stem
        else:
            parent = Path('.') if src == '-' else Path(src).parent
            out_dir = parent / (stem + '_assets')

        broken: list[str] = []
        base_removed = csp_removed = False
        assets = 0

        if args.css_only or args.js_only:
            kind = 'css' if args.css_only else 'js'
            files = _collect_files(html_text, kind)
            assets = len(files)
            audit_records = _records_from_files(files)
        else:
            rw = AssetRewriter(html_text, {
                'extractCss': not args.no_css,
                'extractJs': not args.no_js,
                'extractSvg': not args.no_svg,
                'extractData': not args.no_data,
                'hashNames': args.hash_names,
            })
            rw.run()
            if args.fetch_remote:
                new_html, extra, mapping = fetch_remote_assets(rw.html_text, rw.files)
                for url, rel in mapping.items():
                    data = extra[rel]
                    rw.files[rel] = data
                    dot = rel.rfind('.')
                    mime = mime_from_ext(rel[dot:].lower()) if dot >= 0 else 'application/octet-stream'
                    rw.records.append({'local': rel, 'mime': mime, 'size': len(data),
                                       'original': url, 'kind': kind_of_mime(mime)})
                if mapping:
                    rw.html_text = new_html
                    rw.files['index.html'] = new_html.encode('utf-8')
            broken = find_broken_refs(rw.files)
            base_removed, csp_removed = rw.base_removed, rw.csp_removed
            assets = len(rw.files) - 1  # exclude index.html
            files = dict(rw.files)
            audit_records = rw.records
            if not args.no_manifest:
                files['manifest.txt'] = build_manifest(
                    name, rw.files, rw.records, rw.html_text, base_removed, csp_removed
                ).encode('utf-8')

        audit = audit_summary(audit_records, files)
        written = _write_files(out_dir, files)
        results.append({
            'source': src, 'ok': True, 'out': str(out_dir),
            'files': len(files), 'assets': assets, 'bytes': written,
            'brokenRefs': broken,
            'baseRemoved': base_removed, 'cspRemoved': csp_removed,
            'audit': audit,
        })

    if args.json:
        print(json.dumps({'ok': not failed, 'results': results}))
    elif not args.quiet:
        for r in results:
            if not r['ok']:
                print(f"✗ {r['source']}: {r['error']}")
                continue
            flags = []
            if r['baseRemoved']:
                flags.append('base removed')
            if r['cspRemoved']:
                flags.append('CSP removed')
            print(f"✓ {r['source']} -> {r['out']}  ({r['assets']} assets, {r['files']} files, {r['bytes'] / 1024:.1f} KB)")
            if flags:
                print('   ' + ', '.join(flags))
            for b in r['brokenRefs']:
                print('   broken: ' + b)
            if args.audit:
                a = r['audit']
                print(f"   audit: {a['assets']} assets, {a['totalBytes']} bytes; output {a['outputBytes']} bytes")
                for k in sorted(a['byKind']):
                    st = a['byKind'][k]
                    print(f"     {k}: {st['count']} file(s), {st['bytes']} bytes")
                for it in a['largest']:
                    print(f"     largest: {it['local']} ({it['size']} bytes, {it['kind']})")

    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
