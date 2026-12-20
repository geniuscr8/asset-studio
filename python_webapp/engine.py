"""
Python port of the Asset Studio extraction engine.
"""
from __future__ import annotations

import base64
import hashlib
import posixpath
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import unquote_to_bytes

def TE(s: str) -> bytes:
    return s.encode('utf-8')

def TD(b: bytes) -> str:
    return b.decode('utf-8', errors='replace')

def hash_bytes(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()

def bytes_to_base64(data: bytes) -> str:
    return base64.b64encode(data).decode('ascii')

def base64_to_bytes(b64: str) -> bytes:
    clean = re.sub(r'\s+', '', str(b64)).replace('-', '+').replace('_', '/')
    clean = re.sub(r'\)+$', '', clean)
    missing = (-len(clean)) % 4
    if missing:
        clean += '=' * missing
    return base64.b64decode(clean, validate=False)

MIME_EXT = {
    'image/svg+xml': '.svg', 'image/x-icon': '.ico', 'image/vnd.microsoft.icon': '.ico',
    'application/x-font-woff': '.woff', 'application/font-woff': '.woff', 'font/woff': '.woff',
    'font/woff2': '.woff2', 'application/x-font-ttf': '.ttf', 'font/ttf': '.ttf',
    'application/x-font-otf': '.otf', 'font/otf': '.otf', 'application/vnd.ms-fontobject': '.eot',
    'image/png': '.png', 'image/jpeg': '.jpg', 'image/gif': '.gif', 'image/webp': '.webp', 'image/avif': '.avif',
    'text/css': '.css', 'text/javascript': '.js', 'application/javascript': '.js',
    'application/json': '.json', 'text/plain': '.txt', 'text/html': '.html', 'text/xml': '.xml',
    'application/xml': '.xml', 'application/manifest+json': '.webmanifest',
    'audio/mpeg': '.mp3', 'audio/ogg': '.ogg', 'audio/wav': '.wav',
    'video/mp4': '.mp4', 'video/webm': '.webm', 'application/pdf': '.pdf',
}
EXT_MIME = {v: k for k, v in MIME_EXT.items()}
EXT_MIME.update({'.jpeg': 'image/jpeg', '.mjs': 'application/javascript', '.htm': 'text/html'})

def ext_from_mime(mime: Optional[str]) -> str:
    if not mime:
        return ''
    clean = mime.split(';', 1)[0].strip().lower()
    return MIME_EXT.get(clean, '')

def mime_from_ext(ext: str) -> str:
    return EXT_MIME.get((ext or '').lower(), 'application/octet-stream')

def kind_of_mime(mime: Optional[str]) -> str:
    m = (mime or '').lower()
    if m.startswith('image/'):
        return 'img'
    if 'css' in m:
        return 'css'
    if 'javascript' in m or 'ecmascript' in m:
        return 'js'
    if re.search(r'font|woff|ttf|otf|eot', m):
        return 'font'
    return 'other'

def is_text_mime(mime: Optional[str]) -> bool:
    m = (mime or '').lower()
    if m.startswith('text/'):
        return True
    return bool(re.search(r'javascript|json|xml|svg', m))

def safe_filename(name: Optional[str]) -> str:
    out = re.sub(r'[^\w.\-]', '_', str(name or 'asset'))
    out = re.sub(r'^[._]+|[._]+$', '', out)
    return out or 'asset'

def relative_to(from_file: str, target: str) -> str:
    slash = from_file.rfind('/')
    from_parts = [] if slash < 0 else from_file[:slash].split('/')
    to_parts = target.split('/')
    common = 0
    while common < len(from_parts) and common < len(to_parts) - 1 and from_parts[common] == to_parts[common]:
        common += 1
    parts = ['..'] * (len(from_parts) - common) + to_parts[common:]
    return '/'.join(parts)

def decode_data_uri(uri: str) -> Dict[str, Any]:
    if not uri or uri[:5].lower() != 'data:':
        return {'ok': False}
    comma = uri.find(',')
    if comma < 0:
        return {'ok': False}
    header = uri[5:comma]
    payload = uri[comma + 1:]
    if not payload:
        return {'ok': False}
    parts = header.split(';')
    mime = (parts[0] or '').strip().lower()
    if not re.match(r'^[a-z0-9.\-+]+/[a-z0-9.\-+]+$', mime):
        return {'ok': False}
    is_base64 = any(p.strip().lower() == 'base64' for p in parts[1:])
    try:
        if is_base64:
            return {'ok': True, 'mime': mime, 'bytes': base64_to_bytes(payload)}
        try:
            data = unquote_to_bytes(payload)
        except Exception:
            data = payload.encode('utf-8', errors='replace')
        return {'ok': True, 'mime': mime, 'bytes': data}
    except Exception:
        return {'ok': False}

def find_data_uris(text: str, markup: bool = False) -> List[Dict[str, int]]:
    results: List[Dict[str, int]] = []
    n = len(text)
    i = 0
    quote: Optional[str] = None
    in_tag = False
    def boundary_before(idx: int) -> bool:
        return idx <= 0 or not re.match(r'[\w\-]', text[idx - 1])
    def is_unquoted_end(ch: str) -> bool:
        return bool(re.match(r'[\s"\'()`<>]', ch))
    while i < n:
        c = text[i]
        if quote:
            if c == '\\':
                i += 2; continue
            if c == quote:
                quote = None; i += 1; continue
            if c == 'd' and text.startswith('data:', i) and boundary_before(i):
                sep = text.find(',', i)
                is_b64 = sep > i and bool(re.search(r';base64', text[i + 5:sep], re.I))
                q_end = i + 5
                while q_end < n and text[q_end] != quote:
                    if text[q_end] == '\\':
                        q_end += 2; continue
                    if is_b64 and text[q_end].isspace():
                        break
                    q_end += 1
                results.append({'start': i, 'end': q_end})
                i = q_end; continue
            i += 1; continue
        if markup:
            if c == '<':
                in_tag = True; i += 1; continue
            if c == '>':
                in_tag = False; i += 1; continue
        if c in ('"', "'", '`') and (not markup or in_tag):
            quote = c; i += 1; continue
        if c == 'd' and text.startswith('data:', i) and boundary_before(i):
            j = i + 5
            while j < n and not is_unquoted_end(text[j]):
                j += 1
            results.append({'start': i, 'end': j})
            i = j; continue
        i += 1
    return results

def replace_ref(text: str, ref: str, replacement: str) -> str:
    if not ref:
        return text
    variants = [('"', '"'), ("'", "'"), ('url(', ')'), ('url("', '")'), ("url('", "')")]
    for left, right in variants:
        text = text.replace(left + ref + right, left + replacement + right)
    return text

def build_preview_html(html: str, files: Dict[str, bytes]) -> str:
    paths = list(files.keys())
    cache: Dict[str, str] = {}
    def to_data_uri(rel: str, stack: List[str]) -> str:
        if rel in cache:
            return cache[rel]
        b = files.get(rel)
        if b is None:
            return rel
        ext = rel[rel.rfind('.'):].lower() if '.' in rel else ''
        mime = mime_from_ext(ext)
        if is_text_mime(mime):
            content = TD(b)
            content = resolve_refs(content, rel, stack + [rel])
            data = 'data:' + mime + ';charset=utf-8;base64,' + bytes_to_base64(TE(content))
        else:
            data = 'data:' + mime + ';base64,' + bytes_to_base64(b)
        cache[rel] = data
        return data
    def resolve_refs(text: str, from_file: str, stack: List[str]) -> str:
        out = text
        for target in paths:
            if target == 'index.html' or target == from_file or target in stack:
                continue
            out = replace_ref(out, relative_to(from_file, target), to_data_uri(target, stack))
        return out
    def repl_script(m: re.Match[str]) -> str:
        pre, _q, ref, post = m.group(1), m.group(2), m.group(3), m.group(4)
        if ref not in files:
            return m.group(0)
        attrs = re.sub(r'\s+', ' ', (pre + ' ' + post)).strip()
        content = TD(files[ref])
        content = resolve_refs(content, ref, [ref])
        content = content.replace('</script', '<\\/script')
        return '<script' + ((' ' + attrs) if attrs else '') + '>' + content + '</scr' + 'ipt>'
    out = re.sub(r'<script\b([^>]*?)\bsrc\s*=\s*(["\'])([^"\']+)\2([^>]*)>([\s\S]*?)</script>', repl_script, html, flags=re.I)
    for target in paths:
        if target == 'index.html':
            continue
        out = replace_ref(out, relative_to('index.html', target), to_data_uri(target, []))
    return out

def collect_external_refs(html: str) -> List[str]:
    refs: Dict[str, bool] = {}
    for m in re.finditer(r"""(?:src|href|poster|data)\s*=\s*["'](https?://[^"']+)["']""", html, re.I):
        refs[m.group(1)] = True
    for m in re.finditer(r"""url\(\s*["']?(https?://[^)"']+)["']?\s*\)""", html, re.I):
        refs[m.group(1)] = True
    return list(refs.keys())

TAG_REF_RE = re.compile(
    r"""<(?:link|script|img|source|video|audio|iframe|embed|object|input|track)\b[^>]*?\b(?:src|href|poster|data)\s*=\s*["']([^"']+)["']""",
    re.I,
)
CSS_URL_RE = re.compile(r"""url\(\s*["']?([^)"']+)["']?\s*\)""", re.I)
CSS_IMPORT_RE = re.compile(r"""@import\s+(?:url\()?["']([^"')]+)["']""", re.I)
SRCSET_RE = re.compile(r"""srcset\s*=\s*["']([^"']+)["']""", re.I)


def _is_external_ref(ref: str) -> bool:
    r = (ref or '').strip()
    if not r or r.startswith(('#', 'data:', 'blob:', 'javascript:', 'mailto:', 'tel:', 'about:')):
        return True
    if r.startswith('//') or re.match(r'^[a-z][a-z0-9+.\-]*:', r, re.I):
        return True
    if '{{' in r or '${' in r or '<%' in r:
        return True
    return False


def _refs_in_text(rel: str, text: str) -> List[str]:
    ext = rel[rel.rfind('.'):].lower() if '.' in rel else ''
    refs: List[str] = []
    if ext in ('.html', '.htm', '.svg'):
        refs += TAG_REF_RE.findall(text)
        for srcset in SRCSET_RE.findall(text):
            for part in srcset.split(','):
                token = part.strip().split(' ')[0] if part.strip() else ''
                if token:
                    refs.append(token)
    if ext in ('.html', '.htm', '.css', '.svg'):
        refs += CSS_URL_RE.findall(text)
        refs += CSS_IMPORT_RE.findall(text)
    return refs


def find_broken_refs(files: Dict[str, bytes]) -> List[str]:
    """References in HTML/CSS/SVG that point at files missing from the archive."""
    broken: List[str] = []
    for rel, data in files.items():
        ext = rel[rel.rfind('.'):].lower() if '.' in rel else ''
        if ext not in ('.html', '.htm', '.css', '.svg'):
            continue
        for ref in _refs_in_text(rel, TD(data)):
            if _is_external_ref(ref):
                continue
            clean = ref.split('?', 1)[0].split('#', 1)[0]
            if not clean:
                continue
            target = posixpath.normpath(posixpath.join(posixpath.dirname(rel), clean))
            if target not in files:
                entry = rel + ' -> ' + ref
                if entry not in broken:
                    broken.append(entry)
    return broken


def audit_summary(records: List[Dict[str, Any]], files: Dict[str, bytes]) -> Dict[str, Any]:
    by_kind: Dict[str, Dict[str, int]] = {}
    total = 0
    for rec in records:
        kind = rec.get('kind') or 'other'
        entry = by_kind.setdefault(kind, {'count': 0, 'bytes': 0})
        entry['count'] += 1
        entry['bytes'] += int(rec.get('size') or 0)
        total += int(rec.get('size') or 0)
    largest = sorted(records, key=lambda r: int(r.get('size') or 0), reverse=True)[:5]
    return {
        'assets': len(records),
        'totalBytes': total,
        'outputBytes': sum(len(b) for b in files.values()),
        'byKind': by_kind,
        'largest': [{'local': r.get('local'), 'size': int(r.get('size') or 0), 'kind': r.get('kind')} for r in largest],
    }


def build_manifest(source_name: str, files: Dict[str, bytes], records: List[Dict[str, Any]], html: str, base_removed: bool, csp_removed: bool) -> str:
    lines: List[str] = []
    lines.append('Apple Card Asset Studio - manifest')
    lines.append('Source file : ' + (source_name or '(unknown)'))
    lines.append('Files       : ' + str(len(files)) + ' (including index.html)')
    lines.append('Assets      : ' + str(len(records)) + ' (unique)')
    lines.append('Removed     : <base href>: ' + ('yes' if base_removed else 'no') + ' | CSP meta: ' + ('yes' if csp_removed else 'no'))
    lines.append('')
    lines.append('ARCHIVE CONTENTS')
    lines.append('================')
    for rel, b in files.items():
        lines.append('  ' + rel + '  (' + str(len(b)) + ' bytes)')
    lines.append('')
    lines.append('EXTRACTED ASSETS')
    lines.append('================')
    for rec in records:
        lines.append('LOCAL : ' + rec['local'])
        lines.append('  kind  : ' + rec['kind'])
        lines.append('  mime  : ' + rec['mime'])
        lines.append('  size  : ' + str(rec['size']) + ' bytes')
        lines.append('  from  : ' + rec['original'])
        lines.append('')
    audit = audit_summary(records, files)
    lines.append('AUDIT')
    lines.append('=====')
    lines.append('  assets : ' + str(audit['assets']) + ' (' + str(audit['totalBytes']) + ' bytes)')
    for kind in sorted(audit['byKind']):
        st = audit['byKind'][kind]
        lines.append('  ' + kind.ljust(6) + ': ' + str(st['count']) + ' file(s), ' + str(st['bytes']) + ' bytes')
    lines.append('  output : ' + str(len(files)) + ' file(s), ' + str(audit['outputBytes']) + ' bytes')
    if audit['largest']:
        lines.append('  largest:')
        for item in audit['largest']:
            lines.append('    - ' + str(item['local']) + ' (' + str(item['size']) + ' bytes, ' + str(item['kind']) + ')')
    lines.append('')
    broken = find_broken_refs(files)
    if broken:
        lines.append('BROKEN REFERENCES (referenced but not in archive)')
        lines.append('=================================================')
        for b in broken:
            lines.append('  - ' + b)
        lines.append('')
    refs = collect_external_refs(html)
    if refs:
        lines.append('EXTERNAL REFERENCES (kept as-is, NOT bundled)')
        lines.append('============================================')
        for r in refs:
            lines.append('  - ' + r)
        lines.append('')
    return '\n'.join(lines)

@dataclass
class AssetRewriter:
    html_text: str
    opts: Dict[str, Any] = field(default_factory=dict)
    files: Dict[str, bytes] = field(default_factory=dict)
    records: List[Dict[str, Any]] = field(default_factory=list)
    text_assets: List[str] = field(default_factory=list)
    seen_hashes: Dict[str, str] = field(default_factory=dict)
    counter: int = 0
    base_removed: bool = False
    csp_removed: bool = False
    plugins: List[Any] = field(default_factory=list)

    def __post_init__(self) -> None:
        o = self.opts or {}
        self.opts = {
            'extractCss': o.get('extractCss', True),
            'extractJs': o.get('extractJs', True),
            'extractSvg': o.get('extractSvg', True),
            'extractData': o.get('extractData', True),
            'hashNames': o.get('hashNames', False),
        }

    def save_bytes(self, data: bytes, mime: str, hint: Optional[str]) -> str:
        h = hash_bytes(data)
        if h in self.seen_hashes:
            return self.seen_hashes[h]
        ext = ext_from_mime(mime) or '.bin'
        base = safe_filename(hint or ('asset_' + str(self.counter).zfill(3)))
        self.counter += 1
        filename = (base + '.' + h[:8] + ext) if self.opts.get('hashNames') else (base + ext)
        i = 1
        while ('assets/' + filename) in self.files:
            filename = base + '_' + str(i) + ext
            i += 1
        rel = 'assets/' + filename
        self.files[rel] = data
        self.seen_hashes[h] = rel
        return rel

    def add_record(self, rec: Dict[str, Any]) -> None:
        if any(r['local'] == rec['local'] for r in self.records):
            return
        self.records.append(rec)

    def apply_plugins(self, text: str, phase: str) -> str:
        """Run user plugins: each is fn(text, rewriter) -> text (or None to keep)."""
        for plugin in self.plugins:
            result = plugin(text, self)
            if isinstance(result, str):
                text = result
        return text

    def ref_for(self, rel: str, from_file: Optional[str]) -> str:
        return relative_to(from_file, rel) if from_file else rel

    def rewrite_data_uris(self, text: str, from_file: Optional[str], markup: bool) -> str:
        if not self.opts.get('extractData', True):
            return text
        found = find_data_uris(text, markup)
        if not found:
            return text
        replacements: List[Tuple[int, int, str]] = []
        for m in found:
            uri = text[m['start']:m['end']]
            decoded = decode_data_uri(uri)
            if not decoded.get('ok'):
                continue
            ctx = text[max(0, m['start'] - 250):m['start']]
            hint = None
            for hm in re.finditer(r"""(?:id|name|alt|class)\s*=\s*["']([\w\-]+)["']""", ctx):
                hint = hm.group(1)
            rel = self.save_bytes(decoded['bytes'], decoded['mime'], hint)
            self.add_record({'local': rel, 'mime': decoded['mime'], 'size': len(decoded['bytes']),
                             'original': (uri[:60] + '…') if len(uri) > 60 else uri,
                             'kind': kind_of_mime(decoded['mime'])})
            replacements.append((m['start'], m['end'], self.ref_for(rel, from_file)))
        out = text
        for start, end, ref in sorted(replacements, key=lambda x: x[0], reverse=True):
            out = out[:start] + ref + out[end:]
        return out

    def rewrite_inline_svgs(self, text: str) -> str:
        if not self.opts.get('extractSvg', True):
            return text
        matches = []
        for m in re.finditer(r'<svg\b[^>]*>[\s\S]*?</svg>', text, re.I):
            if re.match(r'<svg\b[^>]*\bdata-keep\b', m.group(0), re.I):
                continue
            matches.append(m)
        if not matches:
            return text
        replacements = []
        for m in matches:
            full = m.group(0)
            idm = re.search(r"""\bid\s*=\s*["']([\w\-]+)["']""", full)
            hint = idm.group(1) if idm else 'inline_svg'
            rel = self.save_bytes(TE(full), 'image/svg+xml', hint)
            self.text_assets.append(rel)
            self.add_record({'local': rel, 'mime': 'image/svg+xml', 'size': len(TE(full)),
                             'original': '<svg …> (' + str(len(full)) + ' chars)', 'kind': 'img'})
            altm = re.search(r"""aria-label\s*=\s*["']([^"']*)["']""", full, re.I) or re.search(r"""<title[^>]*>([\s\S]*?)</title>""", full, re.I)
            alt = (altm.group(1).strip() if altm else '').replace('"', '&quot;')
            replacements.append((m.start(), m.end(), '<img src="' + rel + '" alt="' + alt + '">'))
        out = text
        for start, end, rep in sorted(replacements, key=lambda x: x[0], reverse=True):
            out = out[:start] + rep + out[end:]
        return out

    def extract_inline_styles(self, text: str) -> str:
        if not self.opts.get('extractCss', True):
            return text
        matches = []
        for m in re.finditer(r'<(style|css)\b([^>]*)>([\s\S]*?)</\1>', text, re.I):
            attrs = m.group(2) or ''
            if re.search(r'\bdata-keep\b', attrs, re.I):
                continue
            matches.append((m.start(), m.end(), m.group(0), m.group(1).lower(), attrs, m.group(3) or ''))
        if not matches:
            return text
        replacements = []
        for start, end, full, tag, attrs, css in matches:
            if not css.strip():
                replacements.append((start, end, full)); continue
            idm = re.search(r"""\bid\s*=\s*["']([\w\-]+)["']""", attrs)
            hint = idm.group(1) if idm else None
            rel = self.save_bytes(TE(css), 'text/css', hint)
            self.text_assets.append(rel)
            self.add_record({'local': rel, 'mime': 'text/css', 'size': len(TE(css)),
                             'original': '<' + tag + '> (' + str(len(css)) + ' chars)', 'kind': 'css'})
            mediam = re.search(r"""media\s*=\s*["']([^"']+)["']""", attrs, re.I)
            media_attr = ' media="' + mediam.group(1) + '"' if mediam else ''
            id_attr = ' id="' + idm.group(1) + '"' if idm else ''
            replacements.append((start, end, '<link rel="stylesheet" href="' + rel + '"' + media_attr + id_attr + '>'))
        out = text
        for start, end, rep in sorted(replacements, key=lambda x: x[0], reverse=True):
            out = out[:start] + rep + out[end:]
        return out

    def extract_inline_scripts(self, text: str) -> str:
        if not self.opts.get('extractJs', True):
            return text
        matches = []
        for m in re.finditer(r'<script\b([^>]*)>([\s\S]*?)</script>', text, re.I):
            attrs = m.group(1) or ''
            if re.search(r'\bdata-keep\b', attrs, re.I):
                continue
            if re.search(r'(^|\s)src\s*=', attrs, re.I):
                continue
            tm = re.search(r"""\btype\s*=\s*["']([^"']+)["']""", attrs, re.I)
            t = (tm.group(1).lower() if tm else 'text/javascript')
            if t not in ('text/javascript', 'application/javascript', 'module'):
                continue
            js = m.group(2) or ''
            if not js.strip():
                continue
            matches.append((m.start(), m.end(), m.group(0), attrs, js, t == 'module'))
        if not matches:
            return text
        replacements = []
        for start, end, full, attrs, js, module in matches:
            idm = re.search(r"""\bid\s*=\s*["']([\w\-]+)["']""", attrs)
            hint = idm.group(1) if idm else None
            rel = self.save_bytes(TE(js), 'application/javascript', hint)
            self.text_assets.append(rel)
            self.add_record({'local': rel, 'mime': 'application/javascript', 'size': len(TE(js)),
                             'original': '<script> (' + str(len(js)) + ' chars)', 'kind': 'js'})
            id_attr = ' id="' + idm.group(1) + '"' if idm else ''
            type_attr = ' type="module"' if module else ''
            replacements.append((start, end, '<script src="' + rel + '"' + type_attr + id_attr + '></scr' + 'ipt>'))
        out = text
        for start, end, rep in sorted(replacements, key=lambda x: x[0], reverse=True):
            out = out[:start] + rep + out[end:]
        return out

    def collect_inline(self) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        text = self.html_text
        if self.opts.get('extractCss', True):
            for m in re.finditer(r'<(style|css)\b([^>]*)>([\s\S]*?)</\1>', text, re.I):
                attrs = m.group(2) or ''
                if re.search(r'\bdata-keep\b', attrs, re.I):
                    continue
                css = m.group(3) or ''
                if not css.strip():
                    continue
                idm = re.search(r"""\bid\s*=\s*["']([\w\-]+)["']""", attrs, re.I)
                out.append({'kind': 'css', 'mime': 'text/css', 'ext': '.css', 'content': css,
                            'hint': (idm.group(1) if idm else None), 'index': m.start(), 'label': '<' + m.group(1).lower() + '>'})
        if self.opts.get('extractJs', True):
            for m in re.finditer(r'<script\b([^>]*)>([\s\S]*?)</script>', text, re.I):
                attrs = m.group(1) or ''
                if re.search(r'\bdata-keep\b', attrs, re.I):
                    continue
                if re.search(r'(^|\s)src\s*=', attrs, re.I):
                    continue
                tm = re.search(r"""\btype\s*=\s*["']([^"']+)["']""", attrs, re.I)
                t = (tm.group(1).lower() if tm else 'text/javascript')
                if t not in ('text/javascript', 'application/javascript', 'module'):
                    continue
                js = m.group(2) or ''
                if not js.strip():
                    continue
                idm = re.search(r"""\bid\s*=\s*["']([\w\-]+)["']""", attrs, re.I)
                out.append({'kind': 'js', 'mime': 'application/javascript', 'ext': '.js', 'content': js,
                            'hint': (idm.group(1) if idm else None), 'index': m.start(), 'label': '<script>'})
        out.sort(key=lambda x: x['index'])
        return out

    def remove_base(self, text: str) -> str:
        if re.search(r'<base\b[^>]*>', text, re.I):
            self.base_removed = True
            return re.sub(r'<base\b[^>]*>', '', text, flags=re.I)
        return text

    def strip_csp(self, text: str) -> str:
        if re.search(r'<meta\b[^>]*http-equiv\s*=\s*["\']?content-security-policy["\']?[^>]*>', text, re.I):
            self.csp_removed = True
            return re.sub(r'<meta\b[^>]*http-equiv\s*=\s*["\']?content-security-policy["\']?[^>]*>', '', text, flags=re.I)
        return text

    def run(self) -> str:
        out = self.extract_inline_scripts(self.html_text)
        out = self.extract_inline_styles(out)
        out = self.rewrite_inline_svgs(out)
        out = self.rewrite_data_uris(out, 'index.html', True)
        processed: Dict[str, bool] = {}
        while True:
            rel = next((r for r in self.text_assets if not processed.get(r)), None)
            if not rel:
                break
            processed[rel] = True
            b = self.files.get(rel)
            if b is None:
                continue
            content = TD(b)
            rewritten = self.rewrite_data_uris(content, rel, False)
            rewritten = self.apply_plugins(rewritten, 'asset')
            if rewritten != content:
                self.files[rel] = TE(rewritten)
        out = self.remove_base(out)
        out = self.strip_csp(out)
        out = self.apply_plugins(out, 'html')
        self.html_text = out
        self.files['index.html'] = TE(out)
        return out

def result_payload(source_name: str, rw: AssetRewriter) -> Dict[str, Any]:
    return {
        'source': source_name,
        'files': {k: bytes_to_base64(v) for k, v in rw.files.items()},
        'records': rw.records,
        'html': rw.html_text,
        'baseRemoved': rw.base_removed,
        'cspRemoved': rw.csp_removed,
        'manifest': build_manifest(source_name, rw.files, rw.records, rw.html_text, rw.base_removed, rw.csp_removed),
        'previewHtml': build_preview_html(rw.html_text, rw.files),
    }
