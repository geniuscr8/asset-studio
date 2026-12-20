import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine import (  # noqa: E402
    AssetRewriter, audit_summary, build_manifest, decode_data_uri,
    find_data_uris, relative_to,
)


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

    def test_hash_names(self):
        rw = AssetRewriter(
            '<style>.a{color:red}</style><img src="data:image/gif;base64,R0lGODlhAQABAIAAAAUEBAAAACwAAAAAAQABAAACAkQBADs=">',
            {'hashNames': True},
        )
        rw.run()
        for rel in rw.files:
            if rel == 'index.html':
                continue
            self.assertRegex(rel, r'^assets/.+\.[0-9a-f]{8}\.[a-z0-9]+$')

    def test_broken_refs(self):
        from engine import find_broken_refs
        rw = AssetRewriter(
            '<html><body><img src="missing.png">'
            '<link rel="stylesheet" href="https://x.com/a.css">'
            '<a href="page2.html">x</a></body></html>'
        )
        rw.run()
        self.assertEqual(find_broken_refs(rw.files), ['index.html -> missing.png'])

    def test_fuzz_scanner(self):
        import random
        rnd = random.Random(42)
        alphabet = 'data:image/png;base64,ABCabc012+/=\'"`()<> \n%'
        for _ in range(300):
            text = ''.join(rnd.choice(alphabet) for _ in range(rnd.randint(0, 120)))
            found = find_data_uris(text, rnd.random() < 0.5)
            prev = -1
            for m in found:
                self.assertGreaterEqual(m['start'], prev)
                self.assertGreaterEqual(m['end'], m['start'])
                self.assertLessEqual(m['end'], len(text))
                prev = m['end']
                decode_data_uri(text[m['start']:m['end']])

    def test_plugins(self):
        rw = AssetRewriter(
            '<html><body><!-- marker --></body></html>',
            plugins=[lambda text, _r: text.replace('<!-- marker -->', '<!-- stamped -->')],
        )
        out = rw.run()
        self.assertIn('<!-- stamped -->', out)
        self.assertNotIn('<!-- marker -->', out)

    def test_audit_summary(self):
        records = [
            {'local': 'assets/a.css', 'size': 10, 'kind': 'css'},
            {'local': 'assets/b.js', 'size': 20, 'kind': 'js'},
        ]
        files = {'assets/a.css': b'x' * 10, 'assets/b.js': b'y' * 20}
        a = audit_summary(records, files)
        self.assertEqual(a['assets'], 2)
        self.assertEqual(a['totalBytes'], 30)
        self.assertEqual(a['byKind']['css']['count'], 1)
        self.assertEqual(a['largest'][0]['local'], 'assets/b.js')

    def test_manifest_contains_audit(self):
        rw = AssetRewriter('<style>.a{color:red}</style>')
        rw.run()
        manifest = build_manifest('x.html', rw.files, rw.records, rw.html_text, rw.base_removed, rw.csp_removed)
        self.assertIn('AUDIT', manifest)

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
