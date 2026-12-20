from __future__ import annotations

import json
import os
import tempfile
import zipfile
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from email.parser import BytesParser
from email.policy import default as email_default

from engine import AssetRewriter, build_preview_html, result_payload

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / 'static'
INDEX = STATIC / 'index.html'
MAX_UPLOAD = 10 * 1024 * 1024  # 10 MB


def _read_file_field(handler: BaseHTTPRequestHandler) -> tuple[str, str]:
    ctype = handler.headers.get('Content-Type', '')
    length = int(handler.headers.get('Content-Length', '0') or '0')
    if length <= 0:
        raise ValueError('Empty request body')
    if length > MAX_UPLOAD:
        raise ValueError('File too large (max 10 MB)')
    body = handler.rfile.read(length)

    # multipart/form-data
    if 'multipart/form-data' in ctype.lower():
        msg = BytesParser(policy=email_default).parsebytes(
            b'MIME-Version: 1.0\r\nContent-Type: ' + ctype.encode('utf-8', 'ignore') + b'\r\n\r\n' + body
        )
        for part in msg.iter_parts():
            if part.get_param('name', header='content-disposition') == 'file':
                filename = part.get_filename() or 'upload.html'
                data = part.get_payload(decode=True) or b''
                return filename, data.decode('utf-8', errors='replace')
        raise ValueError('Missing "file" field')

    # raw body fallback
    return 'upload.html', body.decode('utf-8', errors='replace')


def _opts_from_query(query: str) -> dict:
    qs = parse_qs(query, keep_blank_values=True)
    def on(name: str, default: bool = True) -> bool:
        if name not in qs:
            return default
        v = (qs.get(name, [''])[0] or '').lower()
        return v not in ('0', 'false', 'no', 'off')
    return {
        'extractCss': on('extractCss', True),
        'extractJs': on('extractJs', True),
        'extractSvg': on('extractSvg', True),
        'extractData': on('extractData', True),
    }


class Handler(BaseHTTPRequestHandler):
    server_version = 'AssetStudioPython/1.0'

    def _send(self, status: int, body: bytes, content_type: str = 'application/octet-stream', headers: dict | None = None) -> None:
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        if headers:
            for k, v in headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode('utf-8')
        self._send(status, body, 'application/json; charset=utf-8')

    def _error(self, status: int, message: str) -> None:
        self._json(status, {'ok': False, 'error': message})

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        if path == '/' or path == '/index.html':
            data = INDEX.read_bytes()
            return self._send(200, data, 'text/html; charset=utf-8')
        if path == '/api/health':
            return self._json(200, {'ok': True, 'name': 'asset-studio-python', 'status': 'healthy'})
        # static files (only from ./static)
        target = (STATIC / path.lstrip('/')).resolve()
        if str(target).startswith(str(STATIC.resolve())) and target.is_file():
            ctype = 'text/plain; charset=utf-8'
            if target.suffix == '.html':
                ctype = 'text/html; charset=utf-8'
            elif target.suffix == '.css':
                ctype = 'text/css; charset=utf-8'
            elif target.suffix == '.js':
                ctype = 'application/javascript; charset=utf-8'
            elif target.suffix == '.json':
                ctype = 'application/json; charset=utf-8'
            elif target.suffix in ('.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg'):
                import mimetypes
                ctype = mimetypes.guess_type(str(target))[0] or 'application/octet-stream'
            return self._send(200, target.read_bytes(), ctype)
        return self._error(404, 'Not found')

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            if path not in ('/api/extract', '/api/collect', '/api/preview', '/api/download-zip'):
                return self._error(404, 'Not found')
            filename, html_text = _read_file_field(self)
            opts = _opts_from_query(parsed.query)
            source = os.path.basename(filename) or 'upload.html'

            if path == '/api/collect':
                # collect-only: return per-block CSS/JS (+ combined) without rewriting
                qs = parse_qs(parsed.query)
                kind = (qs.get('kind', ['css'])[0] or 'css').lower()
                rw = AssetRewriter(html_text, {
                    'extractCss': kind == 'css',
                    'extractJs': kind == 'js',
                    'extractSvg': False,
                    'extractData': False,
                })
                items = rw.collect_inline()
                out_files = {}
                records = []
                combined = []
                counter = 0
                for it in items:
                    counter += 1
                    base = (it.get('hint') or (('style_' if it['kind'] == 'css' else 'script_') + str(counter).zfill(3)))
                    # sanitize
                    import re as _re
                    base = _re.sub(r'[^\w.\-]', '_', base).strip('._') or ('asset_' + str(counter))
                    rel = f"assets/{base}{it['ext']}"
                    n = 1
                    while rel in out_files:
                        rel = f"assets/{base}_{n}{it['ext']}"
                        n += 1
                    data = it['content'].encode('utf-8')
                    import base64 as _b64
                    out_files[rel] = _b64.b64encode(data).decode('ascii')
                    records.append({'local': rel, 'mime': it['mime'], 'size': len(data), 'original': it['label'] + f" ({len(it['content'])} chars)", 'kind': it['kind']})
                    combined.append(f"/* ===== {rel} ===== */\n{it['content']}")
                if items:
                    cname = 'assets/combined.css' if kind == 'css' else 'assets/combined.js'
                    cdata = ('\n\n'.join(combined)).encode('utf-8')
                    import base64 as _b64
                    out_files[cname] = _b64.b64encode(cdata).decode('ascii')
                    records.append({'local': cname, 'mime': 'text/css' if kind == 'css' else 'application/javascript', 'size': len(cdata), 'original': f'combined {kind.upper()}', 'kind': kind})
                return self._json(200, {'ok': True, 'source': source, 'mode': kind + '-only', 'files': out_files, 'records': records, 'html': html_text, 'baseRemoved': False, 'cspRemoved': False})

            # full extract
            rw = AssetRewriter(html_text, opts)
            rw.run()
            payload = result_payload(source, rw)

            if path == '/api/preview':
                return self._send(200, payload['previewHtml'].encode('utf-8'), 'text/html; charset=utf-8')

            if path == '/api/download-zip':
                import io
                buf = io.BytesIO()
                with zipfile.ZipFile(buf, 'w', compression=zipfile.ZIP_DEFLATED) as z:
                    for rel, b in rw.files.items():
                        z.writestr(rel, b)
                    z.writestr('manifest.txt', payload['manifest'])
                data = buf.getvalue()
                name = (os.path.splitext(source)[0] or 'site') + '_assets.zip'
                return self._send(200, data, 'application/zip', {
                    'Content-Disposition': f'attachment; filename="{name}"'
                })

            # /api/extract
            return self._json(200, {'ok': True, **payload})

        except ValueError as e:
            return self._error(400, str(e))
        except Exception as e:
            return self._error(500, f'Processing failed: {e}')

    def log_message(self, fmt: str, *args: object) -> None:
        # quieter default; keep errors visible
        if ' 200 ' in (fmt % args) or ' 304 ' in (fmt % args):
            return
        super().log_message(fmt, *args)


def run(host: str = '127.0.0.1', port: int = 5174) -> None:
    server = ThreadingHTTPServer((host, port), Handler)
    print(f'Asset Studio Python webapp running at http://{host}:{port}/')
    print('Press Ctrl+C to stop.')
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    import argparse
    p = argparse.ArgumentParser(description='Asset Studio Python webapp')
    p.add_argument('--host', default='127.0.0.1')
    p.add_argument('--port', type=int, default=5174)
    args = p.parse_args()
    run(args.host, args.port)
