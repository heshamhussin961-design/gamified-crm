"""Official DARI export and visible Dubai UI tables, without paid source APIs."""
import argparse
import csv
import io
import json
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from common import SourceUnavailable, browser_lock, digest, guard, output_folder, save, source_page, stamp


def collect_dari(browser, root):
    page = source_page(browser, 'www.dari.ae', 'https://www.dari.ae/adrec/MarketDetails.html')
    page.reload(wait_until='domcontentloaded', timeout=60000)
    page.get_by_text(re.compile(r'\d+ out of [\d,]+')).wait_for(timeout=60000)
    body = guard(page, 'www.dari.ae')
    count_match = re.search(r'\d+ out of ([\d,]+)', body)
    if not count_match:
        raise SourceUnavailable('dari_source_count_missing')
    total = int(count_match[1].replace(',', ''))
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
    cdp.send('Browser.setDownloadBehavior', {'behavior': 'allowAndName', 'downloadPath': str(root), 'eventsEnabled': True})
    try:
        page.locator('#exportTableBtn').click()
        for _ in range(120):
            page.wait_for_timeout(1000)
            if started and finished.get(started[0]['guid']) in ('completed', 'canceled'):
                break
        if len(started) != 1 or finished.get(started[0]['guid']) != 'completed':
            raise SourceUnavailable('dari_export_failed')
        guid = started[0]['guid']
        if not re.fullmatch('[a-f0-9-]{36}', guid):
            raise SourceUnavailable('dari_invalid_download_identity')
        path = root / 'recent_sales.csv'; (root / guid).replace(path)
    finally:
        cdp.send('Browser.setDownloadBehavior', {'behavior': 'default', 'eventsEnabled': False})
        cdp.detach()
    content = path.read_text(encoding='utf-8-sig')
    rows = list(csv.reader(io.StringIO(content)))
    if not rows or len(rows[0]) != 14 or len(rows) - 1 != total:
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
            # Release the large in-memory sales table after its official export.
            from urllib.parse import urlsplit
            for page in browser.contexts[0].pages:
                if urlsplit(page.url).hostname == 'www.dari.ae':
                    page.close()
        else:
            raise SourceUnavailable('dubai_collector_not_yet_verified')
        save(root / 'manifest.json', {'sources': [result]})
        print(json.dumps(result))


if __name__ == '__main__':
    main()
