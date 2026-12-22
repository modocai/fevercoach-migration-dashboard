"""The public QA contract contains counters only. No free-form text or article paths."""

import base64
import json
import re
import subprocess
from datetime import timedelta, timezone

from dashboard_data import require, timestamp
from sync_github import FetchError

LANGS = {
    "en": "영어",
    "ko": "한국어",
    "es": "스페인어",
    "zh": "중국어",
    "vi": "베트남어",
    "fr": "프랑스어",
}
WIDTHS = {"390": "모바일", "1440": "데스크톱"}
FIELDS = {
    "sha",
    "run",
    "at",
    "languages",
    "clicks",
    "pages",
    "not_found",
    "errors",
    "broken",
    "pairs",
    "incomplete",
}
SITE = "https://github.com/modocai/fevercoach-website"


def number(n):
    return type(n) is int and 0 <= n <= 1_000_000


def validate(row, now):
    require(type(row) is dict and set(row) == FIELDS, "unexpected preview fields")
    require(
        isinstance(row["sha"], str) and re.fullmatch("[0-9a-f]{40}", row["sha"]),
        "invalid preview SHA",
    )
    require(type(row["run"]) is int and 0 < row["run"] < 10**16, "invalid run")
    require(
        isinstance(row["at"], str)
        and re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", row["at"]
        )
        and timestamp(row["at"]) <= timestamp(now) + timedelta(minutes=2),
        "invalid QA time",
    )
    for key, keys, size in (("languages", LANGS, 4), ("clicks", WIDTHS, 3)):
        group = row[key]
        require(
            type(group) is dict and group.keys() == keys.keys(), "invalid QA grouping"
        )
        for counts in group.values():
            require(
                type(counts) is list
                and len(counts) == size
                and all(map(number, counts)),
                "invalid QA counters",
            )
            if key == "languages":
                wix, preview, missing, extra = counts
                require(
                    wix > 0 and wix - missing == preview - extra >= 0,
                    "inconsistent QA inventory",
                )
            else:
                require(sum(counts) > 0, "empty click run")
    require(
        all(
            number(row[k])
            for k in ("pages", "not_found", "errors", "broken", "pairs", "incomplete")
        ),
        "invalid QA count",
    )
    require(
        row["pages"] > 0
        and row["not_found"] <= row["errors"] <= row["pages"]
        and row["incomplete"] <= 2 * row["pairs"],
        "inconsistent QA summary",
    )
    return row


def validate_history(qa, now):
    require(
        type(qa) is dict
        and set(qa) == {"runs", "retained"}
        and type(qa["retained"]) is bool,
        "invalid QA history",
    )
    runs = qa["runs"]
    require(type(runs) is list and 1 <= len(runs) <= 2, "invalid QA runs")
    for run in runs:
        validate(run, now)
    require(
        len(runs) == 1 or timestamp(runs[0]["at"]) > timestamp(runs[1]["at"]),
        "invalid QA order",
    )
    return qa


def collect(client, previous, now):
    prior = (previous or {}).get("qa", {}).get("runs", [])
    try:
        data = client.api(
            "repos/modocai/fevercoach-website/contents/summary.json?ref=qa-snapshots"
        )
        require(
            data["encoding"] == "base64" and len(data["content"]) < 5000,
            "invalid QA source",
        )
        latest = validate(json.loads(base64.b64decode(data["content"])), now)
        if prior and latest == prior[0]:
            return {"runs": prior, "retained": False}
        return validate_history({"runs": [latest] + prior[:1], "retained": False}, now)
    except (
        OSError,
        subprocess.TimeoutExpired,
        RecursionError,
        FetchError,
        ValueError,
        TypeError,
        KeyError,
        OverflowError,
        AttributeError,
    ):
        return {"runs": prior, "retained": True} if prior else None


def totals(row):
    return sum(x[2] for x in row["languages"].values()), sum(
        x[2] for x in row["clicks"].values()
    )


CSS = """
#preview-qa{display:grid;gap:16px;padding:20px;border:1px solid var(--line);background:var(--surface);border-radius:12px;min-width:0}
#preview-qa .qa-head,#preview-qa .qa-line{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px}
#preview-qa .qa-status{font-weight:600;color:var(--gate);background:var(--gate-soft);font-size:13px;border-radius:6px;padding:5px 10px}
#preview-qa .qa-status.good{background:var(--ok-soft);color:var(--ok)}
#preview-qa .qa-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px}
#preview-qa .qa-grid>div{background:var(--bg);border-radius:8px;padding:12px}
#preview-qa .qa-grid b{display:block;font:600 24px/1.5 var(--font-num);letter-spacing:-.04em}
#preview-qa small,#preview-qa .qa-line{color:var(--muted);font-size:12px}
#preview-qa summary{cursor:pointer;color:var(--doing);font-weight:600}
#preview-qa .qa-lang{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px;padding:16px 0}
#preview-qa progress{width:100%;height:9px;accent-color:var(--doing)}
#preview-qa a{font-size:13px}
@media(max-width:630px){#preview-qa{padding:14px}#preview-qa .qa-grid,#preview-qa .qa-lang{grid-template-columns:repeat(2,minmax(0,1fr))}}
"""


def panel(qa, now):
    head = '<section id="preview-qa"><div class="qa-head"><h2>프리뷰 QA</h2>'
    if not qa:
        return head + "</div><small>아직 확인된 검사 결과가 없습니다.</small></section>"
    validate_history(qa, now)
    row, *previous = qa["runs"]
    missing, failed = totals(row)
    total = sum(x[0] for x in row["languages"].values())
    passed, warn, _ = map(sum, zip(*row["clicks"].values()))
    checks = passed + warn + failed
    stale = timestamp(now) - timestamp(row["at"]) >= timedelta(days=1)
    stamp = (
        timestamp(row["at"])
        .astimezone(timezone(timedelta(hours=9)))
        .strftime("%Y.%m.%d %H:%M")
    )
    if qa["retained"]:
        status = (
            "갱신 실패 · 24시간 경과 · 재검사 필요"
            if stale
            else "갱신 실패 · 이전 결과"
        )
    elif stale:
        status = "24시간 경과 · 재검사 필요"
    elif missing or failed or row["errors"] or row["incomplete"] or row["broken"]:
        status = "전환 보류"
    elif not row["pairs"]:
        status = "화면 미검사 · 재검사 필요"
    else:
        status = "경고 확인 필요" if warn else "표본 검사 통과"
    tone = " good" if status == "표본 검사 통과" else ""
    parts = [
        head,
        f'<span class="qa-status{tone}">{status}</span></div>',
        f'<div class="qa-line"><span>{stamp} KST · 기준 커밋 {row["sha"][:7]}</span>'
        f'<a href="{SITE}/actions/runs/{row["run"]}">팀 전용 실행 기록 ↗</a></div>',
    ]
    if previous:
        m, f = totals(previous[0])
        parts.append(
            f"<small>직전 게시 결과 대비 누락 {missing - m:+,}편 · 클릭 실패 {failed - f:+,}건</small>"
        )
    parts.append('<div class="qa-grid">')
    for title, value, note in [
        ("사이트맵 누락", f"{missing:,}편", f"Wix 글 {total:,}편 기준"),
        ("클릭 실패", f"{failed}건", f"{checks}단계 중 경고 {warn}건"),
        (
            "경로 검사 오류",
            f"{row['errors']}건",
            f"{row['pages']}개 검사 · 404 {row['not_found']}건",
        ),
        (
            "이미지 오류",
            f"{row['broken']}건",
            f"{row['pairs']}쌍 · 캡처 실패 {row['incomplete']}건",
        ),
    ]:
        parts.append(f"<div>{title}<b>{value}</b><small>{note}</small></div>")
    parts.append(
        '</div><details><summary>언어별 글 일치 현황과 기기별 클릭 결과</summary><div class="qa-lang">'
    )
    for code, name in LANGS.items():
        wix, _, gap, extra = row["languages"][code]
        parts.append(
            f'<div>{name}<div class="qa-line">{wix - gap:,} / {wix:,}편</div>'
            f'<progress aria-label="{name} 일치" value="{wix - gap}" max="{wix}"></progress>'
            f"<small>누락 {gap:,} · 추가 {extra:,}</small></div>"
        )
    parts.append("</div>")
    for width, name in WIDTHS.items():
        a, b, c = row["clicks"][width]
        parts.append(
            f'<div class="qa-line"><span>{name} {width}px</span><span>통과 {a} · 경고 {b} · 실패 {c}</span></div>'
        )
    parts.append(
        "</details><small>공개 글 경로는 6개 언어 전체를 비교합니다. 클릭은 영·한·스 3개 언어, HTTP와 화면은 표본 검사입니다. 누락과 404는 별도 집계합니다.</small></section>"
    )
    return "".join(parts)
