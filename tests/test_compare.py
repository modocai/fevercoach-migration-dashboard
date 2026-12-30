import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
ORIGINS = ("https://www.fevercoach.us", "https://fevercoach-website.vercel.app")
# A pasted address may name the apex domain. The page only compares against it and never loads it.
INPUT_ONLY = ("https://fevercoach.us",)


class ComparePageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = (ROOT / "compare.html").read_text(encoding="utf-8")

    def test_only_allowed_origins_are_referenced(self):
        urls = re.findall(r"""https?://[^\s'"<>]+""", self.html, flags=re.IGNORECASE)
        self.assertGreaterEqual(len(urls), 2)
        for url in urls:
            parts = urlsplit(url)
            self.assertIn(f"{parts.scheme}://{parts.netloc}", ORIGINS + INPUT_ONLY, f"Unexpected URL: {url}")

    def test_no_external_resources_or_network_calls(self):
        lowered = self.html.lower()
        for forbidden in ("<script src", "<link", "fetch(", "xmlhttprequest"):
            self.assertNotIn(forbidden, lowered)

    def test_no_em_dash(self):
        self.assertNotIn("\u2014", self.html)

    def test_preset_paths_start_with_slash(self):
        match = re.search(r"const\s+PAGES\s*=\s*\[(.*?)\];", self.html, flags=re.DOTALL)
        self.assertIsNotNone(match, "PAGES array not found")
        paths = re.findall(r"path:\s*'([^']*)'", match.group(1))
        self.assertGreater(len(paths), 0)
        for path in paths:
            self.assertTrue(path.startswith("/"), f"Path must start with '/': {path}")
            self.assertFalse(path.startswith("//"), f"Path must not start with '//': {path}")

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_typed_paths_never_choose_the_host(self):
        # The URL helpers are pure functions, so run the page's own copy of them in node.
        helpers = self.html[self.html.index("const WIX"):self.html.index("const PAGES")]
        helpers += self.html[self.html.index("function cleanPath"):self.html.index("function setPaneUrl")]
        accepted = ["/", "/blog?x=1#top", "/ko/post/아이-콧물", "/%2F%2Fevil.example", "blog",
                    "https://www.fevercoach.us/blog", "https://fevercoach.us/ko/blog?showMobileView=true",
                    "https://fevercoach-website.vercel.app/es"]
        rejected = ["/..//evil.example/x", "/.//evil.example", "//evil.example", "/\\evil.example", "javascript:alert(1)",
                    "https://evil.example/", "https://www.fevercoach.us.evil.example/blog", "/a b"]
        script = helpers + "console.log(JSON.stringify(%s.map(c => { const p = cleanPath(c); "
        script += "return p === null ? null : [p, buildUrl(WIX, p, true), buildUrl(NEW, p, false)]; })));"
        out = json.loads(subprocess.run(["node", "-e", script % json.dumps(accepted + rejected)], capture_output=True, text=True, check=True).stdout)
        built = [url for row in out if row for url in row[1:]]
        hosts = {urlsplit(origin).netloc for origin in ORIGINS}
        self.assertEqual([url for url in built if urlsplit(url).netloc not in hosts], [])
        self.assertEqual(out[1][1:], ["https://www.fevercoach.us/blog?x=1&showMobileView=true", "https://fevercoach-website.vercel.app/blog?x=1"])
        # A bare path and an address pasted from either site keep only the path; Wix's phone flag is dropped.
        self.assertEqual([row and row[0] for row in out[4:8]], ["/blog", "/blog", "/ko/blog", "/es"])
        self.assertEqual(out[len(accepted):], [None] * len(rejected))


if __name__ == "__main__":
    unittest.main()
