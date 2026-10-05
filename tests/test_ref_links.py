"""لينك واتساب لكل موظف (modules/ref_links.py)."""
import modules.ref_links as R


def test_code_regex_reads_prefilled_message():
    m = R._CODE_RX.search('مرحبا، شفت الفيديو بتاعكم على تيك توك وعايز تفاصيل (كود ab3k-tt)')
    assert m and m.group(1) == 'ab3k' and m.group(2) == 'tt'


def test_go_redirects_to_company_whatsapp_with_code(client, monkeypatch):
    monkeypatch.setattr(R, '_company_whatsapp', lambda: '971500000000')
    r = client.get('/go/ab3k-ig')
    assert r.status_code == 302
    assert r.location.startswith('https://wa.me/971500000000?text=')
    assert 'ab3k-ig' in r.location


def test_go_rejects_unknown_platform(client, monkeypatch):
    monkeypatch.setattr(R, '_company_whatsapp', lambda: '971500000000')
    assert client.get('/go/ab3k-zz').status_code == 404


def test_go_without_company_whatsapp_is_503(client, monkeypatch):
    monkeypatch.setattr(R, '_company_whatsapp', lambda: '')
    assert client.get('/go/ab3k-ig').status_code == 503
