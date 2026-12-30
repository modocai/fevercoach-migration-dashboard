import csv
import sys
from collections import Counter
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from audit_public_seo import assess, collect_target_paths, route
from dashboard_data import ROOT, read_json
from site_review import FIELDS, REVIEW_IMAGES, visual_review


class SiteReviewTests(unittest.TestCase):
    def setUp(self):
        self.path = '/post/example'
        self.other = '/es/post/ejemplo'
        self.page = dict(status=200, lang='en', h1='Example', title='Example', description='',
                         path=self.path, redirects=[], image='https://www.fevercoach.us/image.png',
                         canonical=self.path, alts={'en-us': self.path, 'es-es': self.other})
        self.row = dict(path=self.path, wix=self.page, new=dict(self.page, alts={'en': self.path, 'es': self.other}))

    def test_translation_requires_return_link_for_correct_language(self):
        for alts, expected in [({'en': self.path}, 'pass'), ({'ko': self.path}, 'fix')]:
            pages = {self.other: {'new': dict(self.page, alts=alts)}}
            self.assertEqual(assess(self.row, pages)['hreflang'], expected)
        self.assertEqual(assess(self.row, {})['hreflang'], 'unknown')

    def test_temporary_redirect_fails_but_unproven_identity_remains_unknown(self):
        for edits, expected in [({'redirects': [301, 308]}, 'pass'), ({'redirects': [302]}, 'fix'),
                                ({'h1': 'Changed heading'}, 'unknown'), ({'status': 404}, 'fix'),
                                ({'status': 429}, 'unknown')]:
            r = dict(self.row, new=dict(self.page, **edits))
            self.assertEqual(assess(r, {})['route'], expected)

    def test_different_image_urls_need_verification(self):
        for image, expected in [('', 'fix'), ('https://example.org/other.webp', 'unknown'),
                                (self.page['image'], 'pass')]:
            self.assertEqual(assess(dict(self.row, new=dict(self.page, image=image)), {})['image'], expected)

    def test_canonical_only_accepts_exact_production_origin(self):
        self.assertIsNone(route('https://www.fevercoach.us.example.org/post/x', 'https://www.fevercoach.us'))

    def test_canonical_requires_wix_target_and_final_path_to_agree(self):
        moved = '/post/moved'
        cases = [
            ('same address', self.path, {}, 'pass'),
            ('Wix canonical differs', moved, {}, 'fix'),
            ('redirect changes Wix canonical', self.path,
             {'redirects': [301], 'path': moved, 'canonical': moved}, 'fix'),
            ('redirect preserves Wix canonical', moved,
             {'redirects': [308], 'path': moved, 'canonical': moved}, 'pass'),
            ('final path differs', self.path,
             {'redirects': [301], 'path': moved}, 'fix'),
            ('Wix canonical unavailable', None, {}, 'unknown'),
            ('new canonical unavailable', self.path, {'canonical': None}, 'fix'),
        ]
        for label, original, edits, expected in cases:
            with self.subTest(label=label):
                row = dict(self.row, wix=dict(self.page, canonical=original),
                           new=dict(self.row['new'], **edits))
                self.assertEqual(assess(row, {})['canonical'], expected)

    def test_saved_blog_ledger_matches_displayed_totals_and_error_examples(self):
        report = read_json(ROOT / 'data/seo-review.json')
        with (ROOT / 'docs/blog-seo-results.csv').open(encoding='utf-8') as stream:
            rows = list(csv.DictReader(stream))
        by_url = {row['source_url']: row for row in rows}
        self.assertEqual(len(by_url), len(rows))
        self.assertEqual(len(rows), report['blog_count'])
        self.assertEqual(Counter(row['target_http'] for row in rows), report['target_http'])
        for field in FIELDS:
            self.assertEqual(Counter(row[field] for row in rows), report['totals'][field])
            for path in report['examples'][field]:
                self.assertEqual(by_url['https://www.fevercoach.us' + path][field], 'fix')

    def test_capture_inventory_and_mobile_first(self):
        view = visual_review()
        self.assertLess(view.index('<h3>모바일'), view.index('<h3>PC'))
        for name in REVIEW_IMAGES:
            self.assertIn('src="' + name + '"', view)
            self.assertTrue((ROOT / name).is_file())
        for row in read_json(ROOT / 'data/visual-review.json'):
            for device, check in row['devices'].items():
                asset = f'assets/review-{device}-{row["section"]}.webp'
                self.assertEqual(asset in REVIEW_IMAGES, check['at'] is not None)
                if check['status'] == 'fix':
                    self.assertTrue(check['note'])

    def test_collect_target_paths_accepts_core_sitemap_and_rejects_unexpected(self):
        index = (
            b'<?xml version="1.0" encoding="UTF-8"?>'
            b'<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
            b'<sitemap><loc>https://www.fevercoach.us/sitemaps/en/1.xml</loc></sitemap>'
            b'<sitemap><loc>https://www.fevercoach.us/sitemaps/core.xml</loc></sitemap>'
            b'</sitemapindex>'
        )
        children = {
            '/sitemaps/en/1.xml': (
                b'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                b'<url><loc>https://www.fevercoach.us/post/example</loc></url>'
                b'</urlset>'
            ),
            '/sitemaps/core.xml': (
                b'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                b'<url><loc>https://www.fevercoach.us/</loc></url>'
                b'<url><loc>https://www.fevercoach.us/blog</loc></url>'
                b'</urlset>'
            ),
        }
        self.assertEqual(collect_target_paths(index, children.__getitem__), {'/post/example'})

        for bad_loc in (
            'https://www.fevercoach.us/sitemaps/other.xml',
            'https://www.fevercoach.us/sitemaps/en/bad.xml',
            'https://evil.example/sitemaps/core.xml',
        ):
            with self.subTest(bad_loc=bad_loc):
                bad_index = (
                    f'<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                    f'<sitemap><loc>{bad_loc}</loc></sitemap></sitemapindex>'
                ).encode()
                with self.assertRaisesRegex(ValueError, 'Unexpected target sitemap'):
                    collect_target_paths(bad_index, children.__getitem__)
