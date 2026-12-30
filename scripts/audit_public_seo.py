"""Read-only audit of the public Wix blog sitemap, its translation links, and published site maps.

Run with requests and lxml installed. The checkpoint contains public metadata and belongs
outside Git; use a new checkpoint for a new measurement. Writes no CMS or GitHub data.
"""
import argparse
import csv
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
from threading import local
from time import sleep
import unicodedata
from urllib.parse import unquote, urljoin, urlsplit
from xml.etree import ElementTree


WIX = 'https://www.fevercoach.us'
NEW = 'https://fevercoach-website.vercel.app'
BLOG = re.compile(r'/(?:[a-z]{2}(?:-[A-Za-z]+)?/)?post/[^/?#]+/?\Z')
TARGET_SITEMAP = re.compile(r'/sitemaps/(?:core|[a-z]{2}/[0-9]+)\.xml')
CHECKS = ('route', 'title', 'description', 'image', 'canonical', 'hreflang')
thread = local()


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def clean(text):
    return ' '.join(unicodedata.normalize('NFC', text or '').split())


def route(url, base):
    parsed = urlsplit(url)
    if parsed.scheme == 'https' and parsed.netloc == urlsplit(base).netloc and not parsed.query and not parsed.fragment:
        return unicodedata.normalize('NFC', unquote(parsed.path)).rstrip('/') or '/'
    return None


def first(nodes):
    return nodes[0] if nodes else ''


def fetch(base, path):
    import requests
    from lxml import html
    if not hasattr(thread, 'http'):
        thread.http = requests.Session()
        thread.http.headers['User-Agent'] = 'FeverCoach migration QA (public SEO comparison)'
    url = base + path
    redirects = []
    for _ in range(6):
        with thread.http.get(url, timeout=(6, 15), allow_redirects=False, stream=True) as resp:
            status = resp.status_code
            if status in (301, 302, 303, 307, 308):
                redirects.append(status)
                url = urljoin(url, resp.headers.get('Location', ''))
                if route(url, base) is None:
                    return {'status': status, 'external': True}
                continue
            if status == 429:
                # Respect the host's cooldown. Keep this response unverified.
                delay = resp.headers.get('Retry-After', '30')
                sleep(int(delay) if delay.isdecimal() else 30)
            if status != 200:
                return {'status': status}
            chunks = bytearray()
            inspect_video = base == WIX and path.startswith(('/es/post/', '/ko/post/'))
            marker = b'</article>' if inspect_video else b'</h1>'
            for block in resp.iter_content(32768):
                chunks.extend(block)
                if marker in chunks[-(len(block) + len(marker)):] or len(chunks) >= 2500000:
                    break
            doc = html.fromstring(bytes(chunks), parser=html.HTMLParser(encoding='utf-8'))
            alts = {n.get('hreflang').lower(): route(n.get('href'), WIX)
                    for n in doc.xpath('//link[@hreflang and @href]') if n.get('hreflang').lower() != 'x-default'}
            h1 = first(doc.xpath('//h1'))
            return {'status': status, 'path': route(url, base), 'redirects': redirects,
                    'lang': doc.get('lang', '').lower().split('-')[0],
                    'video_candidate': bool(inspect_video and doc.xpath(
                        '//*[@data-hook="post-description"]//*[@data-hook="video-player" or self::video or '
                        '(self::iframe and contains(@src,"youtu"))]')),
                    'h1': clean(h1.text_content()) if hasattr(h1, 'text_content') else '',
                    'title': clean(first(doc.xpath('//title/text()'))),
                    'description': clean(first(doc.xpath('//meta[@name="description"]/@content'))),
                    'canonical': route(first(doc.xpath('//link[@rel="canonical"]/@href')), WIX),
                    'image': first(doc.xpath('//meta[@property="og:image"]/@content')), 'alts': alts}
    return {'status': 0}


def measure(path):
    import requests
    row = {'path': path, 'at': now()}
    for key, base in [('wix', WIX), ('new', NEW)]:
        try:
            row[key] = fetch(base, path)
        except (requests.RequestException, ValueError, OSError):
            row[key] = {'status': 0}
    return row


def verdict(value):
    return 'pass' if value else 'fix'


def assess(row, pages):
    old, new = row['wix'], row['new']
    out = dict.fromkeys(CHECKS, 'unknown')
    if old['status'] != 200:
        return out
    if new['status'] != 200:
        if new['status'] in (404, 410) or new.get('external'):
            out['route'] = 'fix'
        return out
    path = row['path']
    if old['h1'] and new['h1']:
        if old['lang'] != new['lang'] or any(x not in (301, 308) for x in new['redirects']):
            out['route'] = 'fix'
        elif old['h1'] == new['h1']:
            out['route'] = 'pass'
        # A changed heading alone does not prove a different article was served.
    out['title'] = verdict(bool(old['title']) and old['title'] == new['title'])
    out['description'] = verdict(old['description'] == new['description'])
    canonical_is_self_referencing = bool(new['canonical']) and new['canonical'] == new['path']
    if not canonical_is_self_referencing:
        out['canonical'] = 'fix'
    elif old.get('canonical'):
        out['canonical'] = verdict(new['canonical'] == old['canonical'])
    if not old['image'] and not new['image']:
        out['image'] = 'na'
    elif not old['image'] or not new['image']:
        out['image'] = 'fix'
    elif old['image'] == new['image']:
        out['image'] = 'pass'
    # Distinct URLs can encode the same artwork; leave unresolved pairs for source-asset verification.
    expected = {lang.split('-')[0]: dest for lang, dest in old['alts'].items()}
    actual = {lang.split('-')[0]: dest for lang, dest in new['alts'].items()}
    if any(v and v != path for v in expected.values()):
        if any(not dest or actual.get(lang) != dest for lang, dest in expected.items()):
            out['hreflang'] = 'fix'
        else:
            back = []
            for dest in set(expected.values()) - {path}:
                target = pages.get(dest, {}).get('new', {})
                if target.get('status') == 200:
                    back.append('pass' if any(lang.split('-')[0] == old['lang'] and linked == path
                                              for lang, linked in target['alts'].items()) else 'fix')
                else:
                    back.append('fix' if target.get('status') in (404, 410) else 'unknown')
            out['hreflang'] = 'fix' if 'fix' in back else 'unknown' if 'unknown' in back else 'pass'
    elif expected and all(dest == path for dest in expected.values()):
        out['hreflang'] = 'na'
    # No Wix translation data is not proof that no translations exist.
    return out


def write_results(pages, wanted, paths, output, summary, sitemap_hash):
    homes = {}
    totals = {key: Counter() for key in CHECKS}
    examples = {key: [] for key in CHECKS}
    target_http = Counter()
    times = []
    missing_sources = 0
    with output.open('w', newline='', encoding='utf-8') as dest:
        writer = csv.DictWriter(dest, fieldnames=('source_url', 'checked_at', 'wix_http', 'target_http', *CHECKS),
                                lineterminator='\n')
        writer.writeheader()
        for path in sorted(wanted):
            row = pages[path]
            checks = assess(row, pages)
            if not BLOG.fullmatch(path):
                homes[path] = dict(checked_at=row['at'], **checks)
                continue
            times.append(row['at'])
            target_http[row['new']['status']] += 1
            missing_sources += row['wix']['status'] != 200
            for key, status in checks.items():
                totals[key][status] += 1
                if status == 'fix' and len(examples[key]) < 5:
                    examples[key].append(path)
            writer.writerow(dict(source_url=WIX + path, checked_at=row['at'], wix_http=row['wix']['status'],
                                 target_http=row['new']['status'], **checks))
    result = dict(homes=homes, blog_count=len(times), sitemap_count=len(paths), sitemap_sha256=sitemap_hash,
                  unavailable_sources=missing_sources, start=min(times), end=max(times), totals=totals,
                  examples=examples, target_http=target_http)
    summary.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def collect_target_paths(index_content, fetch_child):
    target_paths = set()
    for loc in ElementTree.fromstring(index_content).findall('{*}sitemap/{*}loc'):
        child = route((loc.text or '').strip(), WIX)
        if not child or not TARGET_SITEMAP.fullmatch(child):
            raise ValueError('Unexpected target sitemap')
        for entry in ElementTree.fromstring(fetch_child(child)).findall('{*}url/{*}loc'):
            p = route((entry.text or '').strip(), WIX)
            if p and BLOG.fullmatch(p):
                target_paths.add(p)
    return target_paths


def main():
    import requests
    args = argparse.ArgumentParser()
    args.add_argument('checkpoint', type=Path)
    args.add_argument('output', type=Path)
    args.add_argument('summary', type=Path)
    options = args.parse_args()
    response = requests.get(WIX + '/blog-posts-sitemap.xml', timeout=30)
    response.raise_for_status()
    xml = ElementTree.fromstring(response.content)
    paths = {route(loc.text, WIX) for loc in xml.findall('{*}url/{*}loc')}
    if not paths or any(not p or not BLOG.fullmatch(p) for p in paths):
        raise ValueError('Unexpected blog sitemap')
    pages = {}
    if options.checkpoint.exists():
        for line in options.checkpoint.read_text().splitlines():
            row = json.loads(line)
            pages[row['path']] = row
    # Localized posts may be absent from the English Wix index and its translation graph.
    # Include the public test site's sitemap paths and confirm each against Wix.
    target_index = requests.get(NEW + '/sitemap.xml', timeout=30)
    target_index.raise_for_status()

    def fetch_sitemap(child):
        response_child = requests.get(NEW + child, timeout=30)
        response_child.raise_for_status()
        return response_child.content

    target_paths = collect_target_paths(target_index.content, fetch_sitemap)
    homes = {'/', '/es', '/ko', '/fr', '/vi', '/zh'}
    source_paths = set(paths)
    wanted = paths | target_paths | homes
    with options.checkpoint.open('a') as log, ThreadPoolExecutor(max_workers=6) as pool:
        while True:
            for p in tuple(wanted):
                for dest in pages.get(p, {}).get('wix', {}).get('alts', {}).values():
                    if dest and BLOG.fullmatch(dest):
                        wanted.add(dest)
                        source_paths.add(dest)
            batch = sorted(wanted - pages.keys())
            if not batch:
                break
            for row in pool.map(measure, batch):
                pages[row['path']] = row
                log.write(json.dumps(row, ensure_ascii=False) + '\n')
                log.flush()
                if len(pages) % 250 == 0:
                    print(len(pages), 'checked', flush=True)
    # A path found only on the target with a definitively retired/missing Wix source
    # is not evidence of an existing original. Transient responses remain unknown.
    wanted = {p for p in wanted if p in source_paths or pages[p]['wix']['status'] not in (404, 410)}
    write_results(pages, wanted, paths, options.output, options.summary, hashlib.sha256(response.content).hexdigest())
    print('Blog sitemap:', len(paths), 'discovered blog translations included:', len(wanted) - len(homes),
          'sitemap SHA-256:', hashlib.sha256(response.content).hexdigest(), flush=True)


if __name__ == '__main__':
    main()
