"""Tests for flexible Excel number import + dedupe endpoint."""

import io
import tempfile

import openpyxl

import import_leads as importer


def _make_xlsx(rows):
    wb = openpyxl.Workbook()
    ws = wb.active
    for r in rows:
        ws.append(r)
    with tempfile.NamedTemporaryFile(delete=False, suffix='.xlsx') as tmp:
        wb.save(tmp.name)
        return tmp.name


def test_read_numbers_single_column():
    path = _make_xlsx([['971501234567'], ['971502222222'], ['971503333333']])
    leads, skipped, dupes = importer.read_excel_numbers(path)
    assert len(leads) == 3
    assert leads[0]['phone_clean'] == '971501234567'
    assert leads[0]['country_code'] == '+971'


def test_read_numbers_skips_header_and_dupes():
    path = _make_xlsx([
        ['phone'],                       # header -> skipped
        ['971501234567'],
        ['971501234567'],               # duplicate
        ['not a number'],               # skipped
    ])
    leads, skipped, dupes = importer.read_excel_numbers(path)
    assert len(leads) == 1
    assert dupes == 1
    assert skipped >= 1


def test_read_numbers_name_and_phone_any_order():
    path = _make_xlsx([['أحمد', '971501234567'], ['971502222222', 'سارة']])
    leads, _, _ = importer.read_excel_numbers(path)
    assert len(leads) == 2
    phones = {ld['phone_clean'] for ld in leads}
    assert phones == {'971501234567', '971502222222'}


# ── endpoint test ───────────────────────────────────────────────
def test_import_numbers_endpoint_dedupes(client, admin_supabase):
    admin_supabase.set_table_default('leads', [])  # nothing existing -> all fresh
    path = _make_xlsx([['971501234567'], ['971502222222']])
    with open(path, 'rb') as f:
        data = {'file': (io.BytesIO(f.read()), 'numbers.xlsx')}
        res = client.post('/api/admin/import/numbers',
                          headers={'Authorization': 'Bearer fake-token'},
                          data=data, content_type='multipart/form-data')
    assert res.status_code == 200
    body = res.get_json()
    assert body['data']['parsed'] == 2
    assert body['data']['already_in_crm'] == 0
    # insert was called with both fresh numbers (FakeSupabase can't echo inserted rows)
    inserts = [c for c in admin_supabase.calls()
               if c.get('op') == 'insert' and isinstance(c.get('data'), list)]
    inserted_phones = {r['phone_clean'] for c in inserts for r in c['data'] if 'phone_clean' in r}
    assert inserted_phones == {'971501234567', '971502222222'}
