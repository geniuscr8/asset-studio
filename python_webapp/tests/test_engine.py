import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine import AssetRewriter, decode_data_uri, find_data_uris, relative_to  # noqa: E402


SAMPLE = """<!DOCTYPE html><html><head>
<base href="https://example.com/app/">
<meta http-equiv="Content-Security-Policy" content="default-src 'self'">
<style>.hero{background:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10'/%3E")}</style>
<script>var pixel = 'data:image/gif;base64,R0lGODlhAQABAIAAAAUEBAAAACwAAAAAAQABAAACAkQBADs=';</script>
</head><body>
<svg id="logo" aria-label="Logo"><circle r="4"/></svg>
<img id="pixel" src="data:image/gif;base64,R0lGODlhAQABAIAAAAUEBAAAACwAAAAAAQABAAACAkQBADs=">
</body></html>"""


class EngineTests(unittest.TestCase):
    def test_relative_to(self):
        self.assertEqual(relative_to('index.html', 'assets/x.png'), 'assets/x.png')
        self.assertEqual(relative_to('assets/style.css', 'assets/x.png'), 'x.png')
        self.assertEqual(relative_to('assets/sub/a.css', 'assets/x.png'), '../x.png')

    def test_decode_data_uri(self):
        d = decode_data_uri('data:text/plain;base64,SGVsbG8=')
        self.assertTrue(d['ok'])
        self.assertEqual(d['bytes'], b'Hello')
        self.assertFalse(decode_data_uri('data:foo,bar')['ok'])

    def test_find_data_uris(self):
        text = '<img src="data:image/png;base64,AAAA">'
        found = find_data_uris(text, True)
        self.assertEqual(len(found), 1)
        self.assertEqual(text[found[0]['start']:found[0]['end']], 'data:image/png;base64,AAAA')

        prose = '<p>It\'s fine.</p><img src="data:image/gif;base64,BBBB">'
        found = find_data_uris(prose, True)
        self.assertEqual(len(found), 1)
        self.assertEqual(prose[found[0]['start']:found[0]['end']], 'data:image/gif;base64,BBBB')

    def test_run_pipeline(self):
        rw = AssetRewriter(SAMPLE, {})
        out = rw.run()
        self.assertNotIn('<base', out)
        self.assertNotIn('Content-Security-Policy', out)
        self.assertEqual(rw.base_removed, True)
        self.assertEqual(rw.csp_removed, True)
        self.assertIn('<img src="assets/logo.svg" alt="Logo">', out)
        self.assertIn('index.html', rw.files)
        gifs = [r for r in rw.records if r['mime'] == 'image/gif']
        self.assertEqual(len(gifs), 1)
        css = next(r for r in rw.records if r['kind'] == 'css')
        css_text = rw.files[css['local']].decode()
        self.assertNotIn('assets/', css_text)

    def test_collect_inline(self):
        rw = AssetRewriter('<style>.a{}</style><css>.b{}</css><script>var x=1</script><script src="x.js"></script>',
                           {'extractJs': False})
        items = rw.collect_inline()
        self.assertEqual([i['kind'] for i in items], ['css', 'css'])
        rw2 = AssetRewriter('<style>.a{}</style><script>var x=1</script><script type="application/ld+json">{}</script>',
                            {'extractCss': False})
        items2 = rw2.collect_inline()
        self.assertEqual([i['kind'] for i in items2], ['js'])


if __name__ == '__main__':
    unittest.main()
