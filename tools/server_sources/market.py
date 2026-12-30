"""Official DARI export and visible Dubai UI tables, without paid source APIs."""
import argparse
import csv
import json
import re
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

if __package__:
    from .common import SourceUnavailable, browser_lock, digest, guard, output_folder, save, stamp
else:  # The server runs this file directly in the browser environment.
    from common import SourceUnavailable, browser_lock, digest, guard, output_folder, save, stamp


_NUMBER = r'(?:\d{1,3}(?:[ ,\u066c\u00a0\u2009\u202f]\d{3}){1,2}|\d{1,9})'
_SALES_COUNTER = re.compile(
    rf'(?<![\d,./])(?:(?P<start>{_NUMBER})\s*(?:[-–—]|to|إلى)\s*)?'
    rf'(?P<shown>{_NUMBER})\s+(?P<link>out\s+of|of|من(?:\s+أصل)?)\s+'
    rf'(?P<total>{_NUMBER})(?!\d|[ .,\u066c\u00a0\u2009\u202f/]\d)',
    re.IGNORECASE,
)


def dari_total(text):
    """Only an unambiguous sales range or 'N out of M' counter can authorize a full export."""
    totals = set()
    for match in _SALES_COUNTER.finditer(re.sub('[\u200e\u200f\u061c]', '', text)):
        if not match['start'] and match['link'].lower() in ('of', 'من'):
            continue  # Page 1 of N is a count of pages.
        start, shown, total = (
            int(re.sub(r'\D', '', match[key] or '1')) for key in ('start', 'shown', 'total')
        )
        if not 0 < start <= shown <= total:
            return None
        totals.add(total)
    return totals.pop() if len(totals) == 1 else None


def collect_dari(browser, root):
    # A single navigation in a dedicated tab. Do not reload a blocked response
    # or close other DARI tabs that belong to the owner.
    page = browser.contexts[0].new_page()
    try:
        response = page.goto('https://www.dari.ae/adrec/MarketDetails.html',
                             wait_until='domcontentloaded', timeout=60000)
        if response and response.status in (401, 403, 429):
            raise SourceUnavailable('source_access_warning')
        if not response or response.status >= 400:
            raise SourceUnavailable('dari_source_unavailable')
        deadline = time.monotonic() + 60
        for _ in range(61):
            body = guard(page, 'www.dari.ae')
            # DARI can serve its maintenance notice with HTTP 200.
            if 'our site is temporarily unavailable' in body.casefold():
                raise SourceUnavailable('dari_source_unavailable')
            total = dari_total(body)
            if total:
                return export_dari(browser, page, root, total, body)
            if time.monotonic() >= deadline:
                break
            page.wait_for_timeout(1000)
        raise SourceUnavailable('dari_counter_missing')
    finally:
        page.close()


def export_dari(browser, page, root, total, body):
    date_scope = {name: page.locator('#' + name).input_value()
                  for name in ('filterFromDate', 'filterToDate')}
    filters = page.locator('select:visible').evaluate_all('(els)=>els.map(e=>e.value)')
    if any(filters):
        raise SourceUnavailable('dari_unexpected_filter')
    # Browser service has PrivateTmp. Save through Chrome's normal download
    # manager into the shared capture directory, not the client's /tmp.
    cdp = browser.new_browser_cdp_session()
    started = []; finished = {}
    cdp.on('Browser.downloadWillBegin', lambda event: started.append(event))
    cdp.on('Browser.downloadProgress', lambda data: finished.update({data['guid']: data['state']}))
    try:
        cdp.send('Browser.setDownloadBehavior', {'behavior': 'allowAndName', 'downloadPath': str(root), 'eventsEnabled': True})
        page.locator('#exportTableBtn').click()
        for _ in range(120):
            page.wait_for_timeout(1000)
            if started and finished.get(started[0]['guid']) in ('completed', 'canceled'):
                break
        else:
            guard(page, 'www.dari.ae')
            raise SourceUnavailable('dari_export_timeout')
        if len(started) != 1 or finished.get(started[0]['guid']) != 'completed':
            raise SourceUnavailable('dari_export_failed')
        guid = started[0]['guid']
        if not re.fullmatch('[a-f0-9-]{36}', guid):
            raise SourceUnavailable('dari_invalid_download_identity')
        path = root / 'recent_sales.csv'; (root / guid).replace(path)
    finally:
        try:
            cdp.send('Browser.setDownloadBehavior', {'behavior': 'default', 'eventsEnabled': False})
        finally:
            cdp.detach()
    # Stream the rows instead of materializing the 100k+ row file twice. The
    # application also checks the exact header, type of every field and SHA256.
    with path.open(encoding='utf-8-sig', newline='') as stream:
        count = 0
        for row in csv.reader(stream, strict=True):
            if len(row) != 14:
                raise SourceUnavailable('dari_export_count_mismatch')
            count += 1
        if count != total + 1:
            raise SourceUnavailable('dari_export_count_mismatch')
    receipt = {'source': 'dari', 'file': path.name, 'sha256': digest(path),
               'captured_at': stamp(), 'source_total': total, 'coverage': 'full_export'}
    save(root / 'dari-visible.json', {'source_url': page.url, 'text': body, 'date_scope': date_scope, **receipt})
    return receipt


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--output', required=True)
    parser.add_argument('--source', choices=('dari', 'dxbinteract'), required=True)
    parser.add_argument('--date', default=(datetime.now(ZoneInfo('Asia/Dubai')).date() - timedelta(days=1)).isoformat())
    args = parser.parse_args(); root = output_folder(args.output)
    from playwright.sync_api import sync_playwright
    with browser_lock(), sync_playwright() as pw:
        browser = pw.chromium.connect_over_cdp('http://127.0.0.1:9223')
        if args.source == 'dari':
            result = collect_dari(browser, root)
        else:
            raise SourceUnavailable('dubai_collector_not_yet_verified')
        save(root / 'manifest.json', {'sources': [result]})
        print(json.dumps(result))


if __name__ == '__main__':
    main()
