"""Inventory API regressions against a synthetic, count-aware query builder."""
from types import SimpleNamespace

import pytest

AUTH = {'Authorization': 'Bearer test-token'}


class Inventory:
    def __init__(self, rows):
        self.rows = list(rows)
        self.sort = []

    def select(self, fields, *, count):
        assert count == 'exact'
        self.fields = fields
        return self

    def eq(self, field, value):
        self.rows = [row for row in self.rows if row[field] == value]
        return self

    def gte(self, field, value):
        self.rows = [row for row in self.rows if row[field] >= value]
        return self

    def order(self, field, *, desc):
        self.sort.append((field, desc))
        return self

    def range(self, start, end):
        assert not hasattr(self, 'start')
        self.start, self.end = start, end
        return self

    def execute(self):
        assert self.sort == [('created_at', True), ('id', True)]
        for field, descending in reversed(self.sort):
            self.rows.sort(key=lambda row: row[field], reverse=descending)
        if self.start and self.start >= len(self.rows):
            exc = ValueError('out of range')
            exc.code = 'PGRST103'
            raise exc
        rows = self.rows[self.start:self.end + 1]
        if '*' not in self.fields:
            rows = [{field: row.get(field) for field in self.fields.split(',')} for row in rows]
        return SimpleNamespace(data=rows, count=len(self.rows))


def seed(monkeypatch, rows):
    import modules.listings as listings
    monkeypatch.setattr(listings, 'db', SimpleNamespace(table=lambda name: Inventory(rows)))


def get(client, query):
    response = client.get('/api/listings', query_string=query, headers=AUTH)
    assert response.status_code == 200
    return response.get_json()['data']


def test_inventory_is_counted_and_pageable_beyond_cap(client, monkeypatch):
    seed(monkeypatch, [{'id': n, 'created_at': 1, 'title': str(n), 'description': 'full'}
                       for n in range(403)])
    pages = [get(client, {'page': n, 'per_page': 2000, 'fields': 'selector'})
             for n in range(1, 4)]
    assert [len(p['listings']) for p in pages] == [200, 200, 3]
    assert all(p['total'] == 403 and p['per_page'] == 200 for p in pages)
    assert [row['id'] for p in pages for row in p['listings']] == list(reversed(range(403)))
    assert 'description' not in pages[0]['listings'][0]
    assert get(client, {})['listings'][0]['description'] == 'full'
    assert get(client, {'page': 4, 'per_page': 200}) == {
        'listings': [], 'page': 4, 'per_page': 200, 'total': 403}


@pytest.mark.parametrize(('rooms', 'ids'), [('0', [0]), ('3', [3]), ('5+', [6, 5]), ('5', [6, 5])])
def test_combined_filters_and_total(client, monkeypatch, rooms, ids):
    seed(monkeypatch, [
        {'id': n, 'created_at': 1, 'bedrooms': n, 'property_type': kind,
         'status': status, 'listing_type': listing_type}
        for kind in ('villa', 'apartment') for status in ('available', 'reserved')
        for listing_type in ('sale', 'rent') for n in range(7)])
    result = get(client, {'bedrooms': rooms, 'property_type': 'villa', 'status': 'available',
                          'listing_type': 'rent'})
    assert result['total'] == len(ids)
    assert [row['id'] for row in result['listings']] == ids


@pytest.mark.parametrize('query', [{'page': 'bad'}, {'page': 0}, {'per_page': -3}, {'bedrooms': 'x'}])
def test_invalid_filters_do_not_show_empty_success(client, query):
    assert client.get('/api/listings', query_string=query, headers=AUTH).status_code == 400


def test_failure_is_distinct_from_empty_inventory(client, monkeypatch):
    import modules.listings as listings
    seed(monkeypatch, [])
    assert get(client, {}) == {'listings': [], 'page': 1, 'per_page': 50, 'total': 0}

    def unavailable(name):
        raise RuntimeError('simulated failure')
    monkeypatch.setattr(listings.db, 'table', unavailable)
    response = client.get('/api/listings', headers=AUTH)
    assert response.status_code == 503
    assert response.get_json()['status'] == 'error'
