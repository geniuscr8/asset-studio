import functools
import os
import sys
import tempfile
import threading
import unittest
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from remote import fetch_remote_assets  # noqa: E402


class _QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass


class RemoteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        root = Path(cls.dir.name)
        (root / 'theme.css').write_text('.a{color:red}', encoding='utf-8')
        (root / 'pixel.gif').write_bytes(b'GIF89a')
        handler = functools.partial(_QuietHandler, directory=str(root))
        cls.httpd = ThreadingHTTPServer(('127.0.0.1', 0), handler)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.dir.cleanup()

    def test_fetch_and_rewrite(self):
        base = f'http://127.0.0.1:{self.port}'
        html = (
            f'<link rel="stylesheet" href="{base}/theme.css">'
            f'<img src="{base}/pixel.gif">'
            f'<img src="{base}/missing.png">'
        )
        files = {}
        new_html, extra, mapping = fetch_remote_assets(html, files, timeout=5)
        self.assertIn('assets/remote/theme.css', extra)
        self.assertIn('assets/remote/pixel.gif', extra)
        self.assertEqual(extra['assets/remote/theme.css'], b'.a{color:red}')
        self.assertIn('assets/remote/theme.css', new_html)
        self.assertNotIn(f'{base}/theme.css', new_html)
        self.assertIn(f'{base}/missing.png', new_html)
        self.assertNotIn(f'{base}/missing.png', mapping)


if __name__ == '__main__':
    unittest.main()
