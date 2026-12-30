"""The list must carry the contact timestamp that its table displays."""
from types import SimpleNamespace


def test_list_includes_last_contact(client, admin_supabase, monkeypatch):
    import modules.leads as leads

    row = {'id': 'L1', 'name': 'Fixture', 'last_contact_at': '2026-11-17T09:00:00Z'}

    class Query:
        def select(self, columns, **kwargs):
            self.columns = {x.strip() for x in columns.split(',')}
            return self

        def __getattr__(self, key):
            if key == 'not_':
                return self
            return lambda *a, **k: self

        def execute(self):
            return SimpleNamespace(data=[{k: v for k, v in row.items() if k in self.columns}], count=1)

    monkeypatch.setattr(leads, 'db', SimpleNamespace(table=lambda name: Query() if name == 'leads' else admin_supabase.table(name)))
    monkeypatch.setattr(leads, 'hidden_lead_owner_ids', lambda _: set())
    response = client.get('/api/leads', headers={'Authorization': 'Bearer test-token'})
    assert response.status_code == 200
    assert response.json['data']['leads'][0]['last_contact_at'] == row['last_contact_at']
