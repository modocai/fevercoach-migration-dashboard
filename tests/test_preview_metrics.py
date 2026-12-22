import base64
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from publication_fixture import NOW, PLAN, REVISION, fixture
from dashboard_data import ROOT, read_json
from public_dashboard import make_state, validate_state, write_site
from preview_metrics import LANGS, collect, panel
from sync_github import FetchError


def sample(at="2026-10-23T15:55:00Z"):
    return dict(
        sha=REVISION,
        run=12345,
        at=at,
        languages={k: [10, 8, 2, 0] for k in LANGS},
        clicks={"390": [20, 1, 0], "1440": [17, 2, 1]},
        pages=20,
        not_found=2,
        errors=3,
        broken=0,
        pairs=12,
        incomplete=0,
    )


def client(row):
    api = Mock()
    api.api.return_value = {
        "encoding": "base64",
        "content": base64.b64encode(json.dumps(row).encode()).decode(),
    }
    return api


class MetricsTest(unittest.TestCase):
    def test_bad_input(self):
        for invalid in [
            {"title": "PRIVATE"},
            {"run": True},
            {"sha": "<script>"},
            {"errors": False},
            {"broken": -1},
            {"at": "2099-10-22T04:00:00Z"},
            {"not_found": 4},
            {"languages": {k: [10, 10, 2, 0] for k in LANGS}},
        ]:
            self.assertIsNone(collect(client({**sample(), **invalid}), None, NOW))

    def test_previous(self):
        previous = {"qa": {"runs": [sample()], "retained": False}}
        api = Mock()
        api.api.side_effect = FetchError("PRIVATE")
        for source in (
            api,
            client(sample("2026-10-23T15:00:00Z")),
            client({"title": "PRIVATE"}),
        ):
            qa = collect(source, previous, NOW)
            self.assertTrue(qa["retained"])
            self.assertNotIn("PRIVATE", panel(qa, NOW))
            self.assertIn("갱신 실패", panel(qa, NOW))
        self.assertEqual(collect(client(sample()), previous, NOW), previous["qa"])
        newer = collect(client(sample("2026-10-23T15:58:00Z")), previous, NOW)
        self.assertEqual(len(newer["runs"]), 2)
        self.assertIn("직전 게시", panel(newer, NOW))
        self.assertIn("재검사 필요", panel(newer, "2026-10-26T08:00:00Z"))

    def test_publication(self):
        old = fixture()
        validate_state(old, PLAN)
        data = collect(client(sample()), None, NOW)
        state = make_state(
            old["snapshot"], PLAN, REVISION, 1, NOW, old["content_report"], data
        )
        self.assertNotEqual(state["build_id"], old["build_id"])
        with tempfile.TemporaryDirectory() as tmp:
            write_site(Path(tmp), state, PLAN, read_json(ROOT / "data/baselines.json"))
            html = (Path(tmp) / "index.html").read_text()
            self.assertIn("전환 보류", html)
            self.assertIn("12편", html)
            self.assertIn("모바일 390px", html)
            self.assertIn("41단계", html)
        state["qa"]["runs"][0]["broken"] = 2
        with self.assertRaises(ValueError):
            validate_state(state, PLAN)

    def test_timeout_keeps_previous_and_shows_stale_state(self):
        import subprocess

        for failure in (subprocess.TimeoutExpired("gh", 120), OSError("unavailable")):
            api = Mock()
            api.api.side_effect = failure
            self.assertIsNone(collect(api, None, NOW))
            previous = {
                "qa": {"runs": [sample("2026-10-22T16:00:00Z")], "retained": False}
            }
            qa = collect(api, previous, NOW)
            self.assertTrue(qa["retained"])
            self.assertIn("갱신 실패", panel(qa, NOW))
            self.assertIn("재검사 필요", panel(qa, NOW))

    def test_pass_requires_visual_coverage(self):
        row = sample()
        row.update(
            languages={lang: [10, 10, 0, 0] for lang in LANGS},
            clicks={"390": [30, 0, 0], "1440": [30, 0, 0]},
            not_found=0,
            errors=0,
            pairs=0,
        )
        qa = {"runs": [row], "retained": False}
        self.assertIn("화면 미검사", panel(qa, NOW))
        row["pairs"] = 12
        self.assertIn("표본 검사 통과", panel(qa, NOW))

    def test_noncanonical_time_cannot_displace_cached_results(self):
        compact = client(sample("2026-10-23T15550000Z"))
        self.assertIsNone(collect(compact, None, NOW))
        previous = {"qa": {"runs": [sample()], "retained": False}}
        for at in ("2026-10-23T15550000Z", "2026-10-23T15:01:00Z"):
            result = collect(client(sample(at)), previous, NOW)
            self.assertTrue(result["retained"])
            self.assertEqual(result["runs"], previous["qa"]["runs"])
