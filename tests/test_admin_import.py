"""Tests for the /api/admin/import endpoint (Excel lead import)."""

import io

import openpyxl


def _auth():
    return {'Authorization': 'Bearer fake-token'}


def _make_xlsx(rows):
    """Build an in-memory .xlsx workbook from (name, phone, project) rows."""
    wb = openpyxl.Workbook()
    ws = wb.active
    for r in rows:
        ws.append(list(r))
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def test_import_requires_admin(client, fake_supabase):
    fake_supabase.set_table_default('employees', {'role': 'sales_agent'})
    buf = _make_xlsx([('Ahmed', '0501234567', 'Samana')])
    res = client.post(
        '/api/admin/import',
        headers=_auth(),
        data={'file': (buf, 'leads.xlsx')},
        content_type='multipart/form-data',
    )
    assert res.status_code == 403


def test_import_no_file(client, admin_supabase):
    res = client.post('/api/admin/import', headers=_auth())
    assert res.status_code == 400


def test_import_rejects_non_excel(client, admin_supabase):
    res = client.post(
        '/api/admin/import',
        headers=_auth(),
        data={'file': (io.BytesIO(b'hello'), 'leads.csv')},
        content_type='multipart/form-data',
    )
    assert res.status_code == 400


def test_import_parses_and_inserts(client, admin_supabase):
    rows = [
        ('Ahmed', '0501234567', 'Samana'),
        ('Sara', '0559876543', 'Verdana'),
        ('Dup', '0501234567', 'Samana'),   # duplicate phone → dropped
        ('NoPhone', '', 'X'),              # no phone → skipped
    ]
    buf = _make_xlsx(rows)
    res = client.post(
        '/api/admin/import',
        headers=_auth(),
        data={'file': (buf, 'leads.xlsx')},
        content_type='multipart/form-data',
    )
    assert res.status_code == 200
    data = res.get_json()['data']
    assert data['parsed'] == 2            # 2 valid unique leads
    assert data['duplicates_in_file'] == 1
    assert data['skipped_no_phone'] == 1
    # leads insert happened on the fake client
    insert_calls = [c for c in admin_supabase.calls() if c.get('op') == 'insert']
    assert insert_calls, 'expected at least one leads insert batch'


def test_import_empty_file_returns_422(client, admin_supabase):
    buf = _make_xlsx([('NoPhone', '', 'X')])
    res = client.post(
        '/api/admin/import',
        headers=_auth(),
        data={'file': (buf, 'leads.xlsx')},
        content_type='multipart/form-data',
    )
    assert res.status_code == 422
