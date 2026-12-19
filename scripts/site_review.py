"""Render reviewed public-site evidence separately from live task status."""
from datetime import timezone
from html import escape
from urllib.parse import quote

from dashboard_data import ROOT, read_json, timestamp

DEVICES = {'mobile': '모바일', 'desktop': 'PC'}
SECTIONS = {'header': '공통 헤더 · 영어 홈', 'home-en': '영어 홈 본문', 'home-es': '스페인어 홈 본문',
            'home-ko': '한국어 홈 본문', 'video-en': '영어 · 빠진 영구치 (영상)', 'image-en': '영어 · 콧물과 독감 예방접종 (이미지)',
            'video-es': '스페인어 · 영상 글', 'image-es': '스페인어 · 콧물과 독감 예방접종 (이미지)',
            'video-ko': '한국어 · 영상 글', 'image-ko': '한국어 · 콧물과 독감 예방접종 (이미지)', 'footer': '공통 푸터 · 영어 홈'}
STATUS = {'pass': '일치', 'fix': '수정 필요', 'unknown': '미확인', 'na': '해당 없음'}
FIELDS = {'route': '기존 주소·언어·본문 제목', 'title': '페이지 제목', 'description': '검색 설명',
          'image': '공유 이미지', 'canonical': '운영 canonical', 'hreflang': '번역본 상호 연결'}
REVIEW_IMAGES = frozenset(f'assets/review-{device}-{part}.webp' for device in DEVICES
                          for part in SECTIONS if part not in ('video-es', 'video-ko'))


def collected(at):
    return f'<time datetime="{escape(at, quote=True)}">{timestamp(at).astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")}</time>'


def visual_review():
    rows = read_json(ROOT / 'data/visual-review.json')
    parts = ['<section class="panel review" id="visual-review"><h2>화면 완성도</h2>'
             '<p>Wix와 공개 시험 사이트를 같은 크기로 비교했습니다. 왼쪽이 Wix, 오른쪽이 새 사이트입니다. '
             '모바일 390×844, PC 1440×900 브라우저 기준입니다. 각 항목을 펼쳐 캡처한 구간과 시각을 확인하세요.</p>']
    for device, label in DEVICES.items():
        parts.append(f'<h3>{label}</h3>')
        for row in rows:
            key = row['section']
            check = row['devices'][device]
            img = f'assets/review-{device}-{key}.webp'
            name = SECTIONS[key]
            parts.append('<details><summary>' + name + ' · ' + STATUS[check['status']] + '</summary>')
            if img in REVIEW_IMAGES:
                parts.append(f'<p>{escape(check["note"])}</p><a href="{img}">'
                             f'<img src="{img}" loading="lazy" decoding="async" alt="{label} {name}, 왼쪽 Wix · 오른쪽 새 사이트"></a>'
                             f'<small>수집 {collected(check["at"])} · '
                             f'<a href="https://www.fevercoach.us{quote(row["path"])}">Wix</a> · '
                             f'<a href="https://fevercoach-website.vercel.app{quote(row["path"])}">새 사이트</a></small>')
            else:
                parts.append('<p>캡처 없음 · 본문에 유튜브 영상이 있는 해당 언어의 Wix 원문 확인 대기</p>')
            parts.append('</details>')
    parts.append('</section>')
    return ''.join(parts)


def seo_review():
    report = read_json(ROOT / 'data/seo-review.json')
    parts = ['<section class="panel review" id="seo-review"><h2>검색 노출과 공유 정보</h2>'
             '<p>Wix 원본과 공개 시험 사이트를 비교했습니다. 운영 도메인 전환 시 robots.txt와 noindex를 다시 확인합니다.</p>'
             '<h3>홈</h3><div class="review-scroll"><table><thead><tr><th>항목</th>']
    homes = report['homes']
    langs = (('/', '영어'), ('/es', '스페인어'), ('/ko', '한국어'),
             ('/fr', '프랑스어'), ('/vi', '베트남어'), ('/zh', '중국어'))
    parts.extend(f'<th>{lang}</th>' for _, lang in langs)
    parts.append('</tr></thead><tbody>')
    for key, title in FIELDS.items():
        parts.append(f'<tr><th scope="row">{title}</th>')
        parts.extend(f'<td>{STATUS[homes[path][key]]}</td>' for path, _ in langs)
        parts.append('</tr>')
    parts.append('</tbody></table></div><p class="note">검색 설명이 양쪽 모두 비어 있으면 원본과 일치한 것으로 집계합니다. '
                 '각 언어의 공개 시험 사이트에서 수집한 값입니다.</p>')
    parts.extend(f'<small>{lang} 수집 {collected(homes[path]["checked_at"])}</small>' for path, lang in langs)
    parts.append(f'<h3>블로그 {report["blog_count"]:,}개 주소</h3><p>Wix 블로그 사이트맵·번역 링크와 공개 시험 사이트의 언어별 사이트맵을 대조했습니다. '
                 f'Wix 블로그 사이트맵 {report["sitemap_count"]:,}개에서 시작했습니다. Wix 응답을 확인하지 못한 주소 {report["unavailable_sources"]:,}개. '
                 f'새 사이트 HTTP 404 {report["target_http"].get("404", 0):,}개. '
                 f'수집 {collected(report["start"])} ~ {collected(report["end"])}.</p>')
    parts.append('<div class="review-scroll"><table><thead><tr><th>항목</th><th>통과</th><th>수정 필요</th>'
                 '<th>미확인</th><th>해당 없음</th></tr></thead><tbody>')
    for key, title in FIELDS.items():
        counts = report['totals'][key]
        if sum(counts.values()) != report['blog_count']:
            raise ValueError('SEO counts do not match the measured blog inventory')
        parts.append(f'<tr><th scope="row">{title}</th>' + ''.join(f'<td>{counts.get(s, 0):,}</td>'
                      for s in ('pass', 'fix', 'unknown', 'na')) + '</tr>')
    parts.append('</tbody></table></div><p class="note">응답이 없거나 같은 이미지인지 판별할 수 없는 경우는 미확인입니다. '
                 'Wix가 자기 주소만 선언한 글은 해당 없음, 원본 번역 정보가 비어 있으면 미확인입니다. 양쪽 모두 공유 이미지가 없는 경우도 해당 없음입니다.</p>')
    if report.get('canonical_evidence_pending'):
        parts.append('<p class="note">12월 2일 자료의 canonical 판정은 재수집 대기 중입니다. '
                     'Wix와 새 사이트의 canonical 원본 값을 다시 확인할 때까지 미확인으로 표시합니다.</p>')
    parts.append('<p class="note">최근 28일 Search Console 페이지별 클릭 순위는 자료 대기 중입니다. '
                 '아래에는 항목마다 주소순으로 최대 5개를 표시합니다.</p>')
    for key, paths in report['examples'].items():
        if not paths:
            continue
        parts.append(f'<details><summary>{FIELDS[key]} · 수정이 필요한 주소</summary><ul>')
        for path in paths:
            parts.append(f'<li><a href="https://www.fevercoach.us{quote(path)}">{escape(path)}</a> · '
                         f'<a href="https://fevercoach-website.vercel.app{quote(path)}">새 사이트</a></li>')
        parts.append('</ul></details>')
    parts.append('<a href="https://raw.githubusercontent.com/modocai/fevercoach-migration-dashboard/main/docs/blog-seo-results.csv">'
                 '전체 주소별 결과와 수집 시각 (CSV)</a></section>')
    return ''.join(parts)
