"""The archive must keep its bounded workers busy without ignoring source stops."""
import contextlib
import json
import threading
import pytest
from tools import archive_offplan_assets as archiver


def fake_rows(monkeypatch, size):
    class Cursor:
        def execute(self, *args):
            pass

        def fetchall(self):
            return [(str(i), 'https://source/' + str(i), None) for i in range(size)]

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

    class Connection:
        def cursor(self):
            return Cursor()

    @contextlib.contextmanager
    def connection():
        yield Connection()

    monkeypatch.setattr(archiver, 'connection', connection)


def test_slow_brochure_does_not_hold_up_next_image(monkeypatch, capsys):
    fake_rows(monkeypatch, 8)
    later_image = threading.Event()
    lock = threading.Lock()
    active = peak = 0
    seen = []
    progressed = []

    def download(org, key, *_):
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
            seen.append(key)
        try:
            if key == '0':
                progressed.append(later_image.wait(1))
            elif key == '3':
                later_image.set()
            return 10
        finally:
            with lock:
                active -= 1

    monkeypatch.setattr(archiver, 'download', download)
    archiver.archive('test-org', 8)
    assert progressed == [True], 'A slow brochure blocked later images despite idle workers'
    assert sorted(seen) == list(map(str, range(8)))
    assert peak <= 3
    result = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert result['saved'] == 8 and result['bytes'] == 80


@pytest.mark.parametrize('error', ['source_http_403', 'source_http_429', 'catalogue_storage_low'])
def test_warning_stops_admitting_new_downloads(monkeypatch, capsys, error):
    fake_rows(monkeypatch, 40)
    started = []

    def download(org, key, *_):
        started.append(key)
        raise RuntimeError(error)

    monkeypatch.setattr(archiver, 'download', download)
    with pytest.raises(SystemExit) as exc:
        archiver.archive('test-org', 40)
    assert exc.value.code == 2
    assert 1 <= len(started) <= 3
    result = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert result['source_stop'] or result['storage_low']
