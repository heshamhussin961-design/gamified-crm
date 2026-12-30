"""Offers must stay tied to the stock that really exists. No sends or live calls."""
from unittest.mock import Mock
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from modules import offers

AUTH = {'Authorization': 'Bearer fake-token'}
XHR = {'X-Requested-With': 'XMLHttpRequest'}
UNIT = {'id': 'l1', 'title': 'Unit 301', 'status': 'available', 'price': 550000,
        'currency': 'AED', 'reference_number': 'U301', 'project_id': 'p1',
        'features': {'source': 'propertyfinder', 'pf_id': '101', 'broker': 'private-owner'},
        'updated_at': '2026-11-11T12:01:00+00:00'}
PROJECT = {'id': 'p2', 'name': 'Tower A', 'status': 'active', 'source': 'reelly_chrome',
           'source_sale_status': 'on_sale', 'total_units': 100, 'sold_units': 51,
           'source_updated_at': '2026-10-10T01:02:03+04:00', 'price_from': 400000,
           'updated_at': '2026-10-15T13:15:00Z'}
OFFER = {'id': 'o1', 'agent_id': 'test-user-id', 'client_phone': 'private-phone',
         'token': 'tok', 'created_at': '2026-11-12T01:02:03Z', 'status': 'draft'}
ITEM = {'id': 'i1', 'offer_id': 'o1', 'listing_id': 'l1', 'snapshot': UNIT}


@pytest.fixture
def stock(admin_supabase, monkeypatch):
    admin_supabase.set_table_default('listings', [dict(UNIT)])
    admin_supabase.set_table_default('offplan_projects', [dict(PROJECT)])
    admin_supabase.set_table_default('projects', [{'id': 'p1', 'name': 'Parent'}])
    admin_supabase.set_table_default('offers', [dict(OFFER)])
    admin_supabase.set_table_default('offer_items', [dict(ITEM)])
    admin_supabase.set_rpc_response('create_inventory_offer', {'id': 'o1', 'status': 'draft'})
    monkeypatch.setattr(offers, '_notify_employee', Mock())
    monkeypatch.setattr(offers, 'send_email', Mock())
    monkeypatch.setattr(offers.whatsapp_client, 'send_text', Mock(return_value={'ok': False}))
    monkeypatch.setattr(offers.wa_gateway, 'send_message', Mock(return_value={'ok': False}))
    return admin_supabase


def creates(fake):
    return [r['args'] for r in fake.rpc_calls() if r['name'] == 'create_inventory_offer']


def test_offer_keeps_server_verified_source_unit_reference_and_price_date(client, stock):
    res = client.post('/api/offers', json={'listing_ids': ['l1'], 'offplan_ids': ['p2'],
                      'price': 1, 'price_source': 'private-source', 'payment_plan': 'Ten payments'}, headers=AUTH)
    assert res.status_code == 201
    call, = creates(stock)
    unit, project = call['p_items']
    assert unit['listing_id'] == 'l1' and project['offplan_id'] == 'p2'
    assert unit['snapshot']['project_id'] == 'p1'
    assert unit['snapshot']['reference_number'] == 'U301'
    assert unit['snapshot']['price'] == 550000
    assert unit['snapshot']['price_source'] == 'propertyfinder'
    assert unit['snapshot']['price_as_of']
    assert project['snapshot']['price_source'] == 'reelly'
    assert project['snapshot']['price_as_of'] == '2026-10-09T21:02:03+00:00'
    assert project['snapshot']['price_from'] == 400000
    assert 'private-owner' not in str(call) and 'private-source' not in str(call)
    assert call['p_offer']['payment_plan'] == [{'label': 'Ten payments'}]


@pytest.mark.parametrize('bad', [
    {'listing_ids': ['l1', 'missing']}, {'offplan_ids': ['missing']},
    {'listing_ids': ['l1', 'l1']}, {'listing_ids': 'l1'}, {'listing_ids': [{'id': 'l1'}]},
    {'listing_ids': ['l1'], 'valid_until': '2000-01-01'},
    {'listing_ids': ['l1'], 'discount_pct': 101},
])
def test_bad_selection_cannot_leave_an_empty_or_partial_draft(client, stock, bad):
    assert client.post('/api/offers', json=bad, headers=AUTH).status_code in (400, 409)
    assert not creates(stock)
    assert not any(call['op'] == 'insert' and 'token' in call['data'] for call in stock.calls())


@pytest.mark.parametrize('patch', [
    {'status': 'reserved'}, {'status': 'sold'}, {'status': 'rented'}, {'status': 'off_market'},
    {'status': None}, {'price': 0}, {'price': -1}, {'price': 'NaN'}, {'price': None},
])
def test_cannot_offer_unavailable_or_unpriced_unit(client, stock, patch):
    stock.set_table_default('listings', [{**UNIT, **patch}])
    res = client.post('/api/offers', headers=AUTH, json={'listing_ids': ['l1'], 'offplan_ids': ['p2']})
    assert res.status_code == 409
    assert not creates(stock)


@pytest.mark.parametrize('patch', [
    {'status': 'sold_out'}, {'status': 'upcoming'}, {'status': 'handed_over'},
    {'sold_units': 100}, {'source_sale_status': 'out_of_stock'}, {'source_sale_status': 'presale'},
    {'source_sale_status': 'sold_out'}, {'price_from': None}, {'source_sale_status': None},
])
def test_project_selection_and_creation_use_same_inventory_rule(client, stock, patch):
    stock.set_table_default('offplan_projects', [{**PROJECT, 'source': 'external', **patch}])
    assert client.get('/api/offplan?offerable=1', headers=AUTH).json['data']['projects'] == []
    assert client.post('/api/offers', headers=AUTH, json={'offplan_ids': ['p2']}).status_code == 409
    assert not creates(stock)


@pytest.mark.parametrize(('current', 'state'), [
    ([UNIT], 'available'), ([{**UNIT, 'status': 'sold'}], 'unavailable'),
    ([{**UNIT, 'price': 555000}], 'price_changed'), ([], 'unverified'),
])
def test_public_offer_rechecks_stock_keeps_quoted_price_and_drops_private_fields(client, stock, current, state):
    stock.set_table_default('listings', current)
    stock.set_table_default('employees', {'full_name': 'Agent', 'email': 'private-email', 'id': 'hidden-id'})
    res = client.get('/api/public/offer/tok')
    assert res.status_code == 200
    data = res.json['data']
    item, = data['items']
    assert item['availability'] == state and item['available'] == (state == 'available')
    assert item['snapshot']['price'] == 550000
    assert item['snapshot']['price_as_of'] == '2026-11-12T01:02:03+00:00'
    assert 'id' not in item['snapshot'] and 'project_id' not in item['snapshot']
    assert 'private-' not in str(data) and 'hidden-id' not in str(data)
    assert 'no-store' in res.headers['Cache-Control']


@pytest.mark.parametrize('reason', ['sold', 'changed', 'deleted', 'expired', 'missing'])
def test_existing_offer_detects_lost_stock_before_sending_or_recording_interest(client, stock, reason):
    if reason == 'expired':
        stock.set_table_default('offers', [{**OFFER, 'valid_until': '2000-01-01'}])
    elif reason == 'missing':
        stock.set_table_default('offer_items', [])
    elif reason == 'deleted':
        stock.set_table_default('offer_items', [{**ITEM, 'listing_id': None}])
    else:
        patch = {'status': 'sold'} if reason == 'sold' else {'price': 1}
        stock.set_table_default('listings', [{**UNIT, **patch}])
    res = client.post('/api/offers/o1/send', json={'channels': ['whatsapp', 'email']}, headers=AUTH)
    assert res.status_code == 409
    offers.whatsapp_client.send_text.assert_not_called()
    offers.wa_gateway.send_message.assert_not_called()
    offers.send_email.assert_not_called()
    res = client.post('/api/public/offer/tok/respond', json={'item_id': 'i1', 'response': 'interested'}, headers=XHR)
    assert res.status_code in (404, 409)
    assert not any(c['op'] == 'update' and set(c['data']) - {'last_seen_at'} for c in stock.calls())


def test_offplan_sellout_also_blocks_an_old_link(client, stock):
    stock.set_table_default('offer_items', [{'id': 'i1', 'offer_id': 'o1', 'offplan_id': 'p2', 'snapshot': PROJECT}])
    stock.set_table_default('offplan_projects', [{**PROJECT, 'sold_units': 100}])
    res = client.get('/api/public/offer/tok')
    assert res.json['data']['items'][0]['available'] is False
    assert client.post('/api/offers/o1/send', json={'channels': ['link']}, headers=AUTH).status_code == 409


def test_offer_list_and_private_receipt_use_live_counts(client, stock):
    stock.set_table_default('listings', [{**UNIT, 'status': 'reserved'}])
    row, = client.get('/api/offers', headers=AUTH).json['data']['offers']
    assert row['items_count'] == row['unavailable_count'] == 1
    assert row['can_share'] is False
    record = client.get('/api/offers/o1', headers=AUTH).json['data']['offer']
    assert record['items'][0]['available'] is False


def test_public_interest_requires_matching_item(client, stock):
    res = client.post('/api/public/offer/tok/respond', json={'item_id': 'other', 'response': 'interested'}, headers=XHR)
    assert res.status_code == 404
    assert not any(c['op'] == 'update' for c in stock.calls())


def test_offerable_listing_selector_filters_zero_prices(client, stock):
    stock.set_table_default('listings', [UNIT, {**UNIT, 'id': 'l2', 'price': 0}])
    rows = client.get('/api/listings?offerable=1', headers=AUTH).json['data']['listings']
    assert [r['id'] for r in rows] == ['l1']
    assert rows[0]['price_source'] == 'propertyfinder'


def test_stale_selection_or_transaction_conflict_cannot_return_a_share_link(client, stock):
    body = {'listing_ids': ['l1'], 'expected_versions': {'l1': 'previous-version'}}
    assert client.post('/api/offers', headers=AUTH, json=body).status_code == 409
    assert not creates(stock)
    stock.set_rpc_response('create_inventory_offer', {'error':'inventory_changed'})
    body['expected_versions']['l1'] = UNIT['updated_at']
    res = client.post('/api/offers', headers=AUTH, json=body)
    assert res.status_code == 409 and 'public_url' not in str(res.json)


def test_offer_details_and_actions_are_scoped_to_the_agent(client, stock):
    stock.set_table_default('employees', {'role':'sales_agent', 'id':'test-user-id'})
    stock.set_table_default('offers', [{**OFFER, 'agent_id': 'colleague'}])
    assert client.get('/api/offers/o1', headers=AUTH).status_code == 404
    assert client.post('/api/offers/o1/send', headers=AUTH, json={'channels':['link']}).status_code == 404
    assert client.delete('/api/offers/o1', headers=AUTH).status_code == 404
    assert not any(c['op'] == 'delete' for c in stock.calls())


def test_copy_does_not_claim_delivery_and_failed_gateway_is_never_retried(client, stock):
    res = client.post('/api/offers/o1/send', headers=AUTH, json={'channels':['link']})
    assert res.status_code == 200 and res.json['data']['sent'] == []
    stock.set_table_default('wa_accounts',[{'id':'account-1'}])
    stock.set_table_default('offers', [{**OFFER, 'client_phone':'971500000000'}])
    res = client.post('/api/offers/o1/send', headers=AUTH, json={'channels':['whatsapp','link']})
    assert res.status_code == 409
    offers.wa_gateway.send_message.assert_called_once()
    offers.whatsapp_client.send_text.assert_not_called()
    assert not any(c['op']=='update' and 'sent_at' in c['data'] for c in stock.calls())


def test_offer_respond_success_checks_both_keys_and_rechecks_do_not_add_views(client, stock):
    assert client.get('/api/public/offer/tok?verify=1').status_code == 200
    assert not any(c['op'] == 'update' for c in stock.calls())
    offers._notify_employee.assert_not_called()
    res = client.post('/api/public/offer/tok/respond', headers=XHR,
                      json={'item_id': 'i1', 'response': 'interested'})
    assert res.status_code == 200
    writes = [c for c in stock.calls() if c['op']=='update' and 'client_response' in c['data']]
    assert len(writes) == 1 and writes[0]['filters'] == {'id':'i1','offer_id':'o1'}


def test_listing_project_must_belong_to_visible_inventory(client, stock):
    assert client.patch('/api/listings/l1', headers=AUTH, json={'project_id':'p1'}).status_code == 200
    assert client.patch('/api/listings/l1', headers=AUTH, json={'project_id':'forbidden'}).status_code == 404
    assert [c['data']['project_id'] for c in stock.calls() if c['op']=='update' and
            'project_id' in c['data']] == ['p1']


def test_customer_button_rechecks_live_stock_and_records_only_valid_responses(client, stock):
    """Exercise the real delegated handlers; currentTarget is the document, not the button."""
    playwright = pytest.importorskip('playwright.sync_api')
    errors = []

    def local_only(route):
        req = route.request
        url = urlsplit(req.url)
        if url.hostname != 'offer.invalid':
            return route.abort()
        path = url.path + ('?' + url.query if url.query else '')
        if req.method == 'POST':
            headers = {'X-Requested-With': req.headers.get('x-requested-with', '')}
            res = client.post(path, headers=headers, json=req.post_data_json)
        else:
            res = client.get(path)
        res.direct_passthrough = False
        route.fulfill(status=res.status_code, body=res.get_data(), content_type=res.content_type)

    with playwright.sync_playwright() as pw:
        if not Path(pw.chromium.executable_path).exists():
            pytest.skip('Local Chromium unavailable')
        browser = pw.chromium.launch(headless=True)
        try:
            page = browser.new_page(viewport={'width': 390, 'height': 844}, service_workers='block')
            page.on('pageerror', lambda exc: errors.append(str(exc)))
            page.route('**/*', local_only)
            page.set_default_timeout(5000)
            page.goto('https://offer.invalid/offer/tok')
            page.locator('.btn-y').wait_for()
            stock.set_table_default('listings', [{**UNIT, 'status':'sold'}])
            page.locator('.btn-y').click()
            page.locator('.availability.blocked').wait_for()
            assert page.locator('.acts').count() == 0
            assert not any(c['op']=='update' and 'client_response' in c['data'] for c in stock.calls())
            stock.set_table_default('listings', [{**UNIT, 'price':555000}])
            page.reload()
            page.locator('.availability.blocked').wait_for()
            assert '550,000' in page.locator('.quote-history').inner_text()
            assert page.locator('.acts').count() == 0
            stock.set_table_default('listings', [UNIT])
            page.reload()
            page.locator('.btn-y').click()
            page.locator('.chosen.yes').wait_for()
            assert sum(c['op']=='update' and 'client_response' in c['data'] for c in stock.calls()) == 1
            assert not errors
        finally:
            browser.close()
