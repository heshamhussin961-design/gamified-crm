"""Non-secret source receipts and bounded, serialized server browser collection."""
import contextlib
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
from datetime import datetime, timezone
from urllib.parse import urlsplit

ROOT = Path('/srv/saeb-browser')
RESERVE = 8 * 1024 ** 3


class SourceUnavailable(RuntimeError):
    """A source requires owner action or no longer matches the verified layout."""


def stamp():
    return datetime.now(timezone.utc).isoformat()


def save(path, data):
    path = Path(path)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, default=str), encoding='utf8')
    tmp.replace(path)


def space(path, extra=0):
    if shutil.disk_usage(path).free < RESERVE + extra:
        raise SourceUnavailable('storage_low')


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


@contextlib.contextmanager
def browser_lock():
    import fcntl
    with (ROOT / 'runtime/collection.lock').open('a') as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise SourceUnavailable('collection_already_running') from exc
        try:
            yield
        finally:
            fcntl.flock(stream, fcntl.LOCK_UN)


def source_page(browser, host, url):
    context = browser.contexts[0]
    pages = [p for p in context.pages if urlsplit(p.url).hostname == host]
    page = pages[0] if pages else context.new_page()
    if not pages:
        page.goto(url, wait_until='domcontentloaded', timeout=60000)
    return page


def guard(page, host):
    if urlsplit(page.url).hostname != host:
        raise SourceUnavailable('source_navigation_changed')
    body = page.locator('body').inner_text(timeout=20000)
    if re.search(r'verify you are human|verifying you are human|too many requests|access denied|checking your browser|performing security verification|security service to protect against malicious bots|vercel security checkpoint|failed to verify your browser', body, re.I):
        raise SourceUnavailable('source_access_warning')
    return body


def output_folder(value):
    path = Path(value).resolve()
    if not path.is_relative_to(ROOT / 'captures') or path == ROOT / 'captures':
        raise ValueError('Capture must be in the dedicated source directory')
    os.umask(0o077)
    path.mkdir(parents=True, exist_ok=True)
    space(path, 50 * 1024 ** 2)
    return path
