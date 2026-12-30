"""Page through a scoped query without interpreting a server page limit as a total."""


class ReportRowsChanged(ValueError):
    """An exact count changed or a previously valid offset disappeared."""


def iter_report_rows(build_query, page_size=1000):
    start = 0
    expected = None
    while True:
        try:
            batch = build_query().order('id').range(start, start + page_size - 1).execute()
        except Exception as exc:
            if start and expected is not None and getattr(exc, 'code', None) == 'PGRST103':
                raise ReportRowsChanged('Report offset changed') from exc
            raise
        rows = batch.data or []
        count = getattr(batch, 'count', None)
        if isinstance(count, int):
            if expected is not None and count != expected:
                raise ReportRowsChanged('Report changed between pages')
            expected = count
        if not rows:
            if expected is not None and start < expected:
                raise ValueError('Missing report page')
            return
        start += len(rows)
        if expected is not None and start > expected:
            raise ValueError('Unexpected report size')
        yield from rows
        if start == expected or (expected is None and len(rows) < page_size):
            return


def read_revenue_page(build_query, start, size, *, expected_revision, accumulate, project=None):
    """Verify a complete, stable ledger before exposing either a page or its totals."""
    import hashlib
    import json

    rows = []
    reads = 0
    encode = json.JSONEncoder(default=str, sort_keys=True).encode

    def build():
        nonlocal reads
        reads += 1
        return build_query()

    # Keep one private prefix digest per 100 visible rows for this request only.
    # Reject a changed prefix early. Never accept until the full digest matches.
    checkpoints = {}
    interval = 100

    def scan(capture):
        seen = set()
        digest = hashlib.sha256()
        source = iter_report_rows(build)
        for row in (project(source) if project else source):
            key = str(row["id"])
            if key in seen:
                raise ReportRowsChanged("Repeated revenue")
            if capture:
                if start <= len(seen) < start + size:
                    rows.append(row)
                accumulate(row)
            seen.add(key)
            digest.update(encode(row).encode() + b"\n")
            if len(seen) % interval == 0:
                if capture:
                    checkpoints[len(seen)] = digest.digest()
                elif checkpoints.get(len(seen)) != digest.digest():
                    raise ReportRowsChanged("Ledger changed during pagination")
        return len(seen), digest.hexdigest()

    count, revision = scan(True)
    if expected_revision is not None and expected_revision != revision:
        raise ReportRowsChanged("Ledger revision expired")
    if (project or reads > 1) and scan(False) != (count, revision):
        raise ReportRowsChanged("Ledger changed during pagination")
    return rows, count, revision
