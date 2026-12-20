"""Fetch and bundle external http(s) assets.

Opt-in and CLI-only: the web API and the browser tool never fetch remote URLs.
"""
from __future__ import annotations

import posixpath
from typing import Dict, Tuple
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from engine import collect_external_refs, ext_from_mime, safe_filename

MAX_REMOTE_BYTES = 5 * 1024 * 1024
DEFAULT_TIMEOUT = 10.0
USER_AGENT = 'asset-studio/0.1 (+https://github.com/geniuscr8/asset-studio)'


def _guess_ext(url: str, ctype: str) -> str:
    ext = ext_from_mime(ctype)
    if ext:
        return ext
    base = posixpath.basename(urlparse(url).path)
    if '.' in base:
        return '.' + base.rsplit('.', 1)[1].lower()
    return '.bin'


def fetch_remote_assets(
    html: str,
    files: Dict[str, bytes],
    max_bytes: int = MAX_REMOTE_BYTES,
    timeout: float = DEFAULT_TIMEOUT,
) -> Tuple[str, Dict[str, bytes], Dict[str, str]]:
    """Download external refs found in `html` and rewrite them to local paths.

    Only http(s) URLs are fetched. Failures (network, 404, too large) are
    skipped and the original reference is left untouched.

    Returns (new_html, extra_files, mapping url -> local path).
    """
    mapping: Dict[str, str] = {}
    extra: Dict[str, bytes] = {}

    for url in collect_external_refs(html):
        if url in mapping:
            continue
        if urlparse(url).scheme.lower() not in ('http', 'https'):
            continue
        try:
            req = Request(url, headers={'User-Agent': USER_AGENT})
            with urlopen(req, timeout=timeout) as resp:  # noqa: S310 - explicit http(s) check
                ctype = resp.headers.get_content_type() or 'application/octet-stream'
                data = resp.read(max_bytes + 1)
        except Exception as exc:  # network error, 404, timeout...
            close = getattr(exc, 'close', None)
            if callable(close):
                close()
            continue
        if len(data) > max_bytes:
            continue
        name = safe_filename(posixpath.basename(urlparse(url).path) or 'remote')
        if '.' in name:
            name = name.rsplit('.', 1)[0]
        ext = _guess_ext(url, ctype)
        rel = 'assets/remote/' + name + ext
        n = 1
        while rel in files or rel in extra:
            rel = 'assets/remote/' + name + '_' + str(n) + ext
            n += 1
        extra[rel] = data
        mapping[url] = rel

    new_html = html
    for url, rel in mapping.items():
        new_html = new_html.replace(url, rel)
    return new_html, extra, mapping
