from datetime import datetime

import pytest


def test_ml_status_endpoint_empty(client, admin_supabase):
    # Set default response for store_items to empty list (no weights)
    admin_supabase.set_table_default('store_items', [])

    headers = {'Authorization': 'Bearer fake-token'}
    resp = client.get('/api/admin/ml/status', headers=headers)
    assert resp.status_code == 200
    data = resp.json
    assert data['status'] == 'success'
    assert data['data']['trained_at'] is None
    assert data['data']['accuracy'] == 0.0

def test_ml_train_endpoint_too_few_samples(client, admin_supabase):
    # صفين بس — قليل على الوضعين (القفل والتفاعل). الرسالة اتغيّرت
    # لما التدريب بقى بيرجع للتفاعل لو مفيش صفقات مقفولة كفاية،
    # فبقت بتقول الأرقام الفعلية بدل نص عام.
    admin_supabase.set_table_default('leads', [
        {'id': '1', 'status': 'closed_won', 'contact_count': 5},
        {'id': '2', 'status': 'closed_lost', 'contact_count': 0}
    ])

    headers = {'Authorization': 'Bearer fake-token'}
    resp = client.post('/api/admin/ml/train', json={'epochs': 10}, headers=headers)
    assert resp.status_code == 400
    assert 'غير كافي' in resp.json['message']

def test_ml_train_endpoint_success(client, admin_supabase):
    mock_leads = [
        {'id': 'lead-1', 'status': 'closed_won', 'contact_count': 5, 'created_at': '2026-06-04T16:16:30Z'},
        {'id': 'lead-2', 'status': 'closed_won', 'contact_count': 3, 'created_at': '2026-06-04T16:16:30Z'},
        {'id': 'lead-3', 'status': 'closed_lost', 'contact_count': 1, 'created_at': '2026-06-04T16:16:30Z'},
        {'id': 'lead-4', 'status': 'closed_lost', 'contact_count': 0, 'created_at': '2026-06-04T16:16:30Z'},
    ]
    admin_supabase.set_table_default('leads', mock_leads)

    # whatsapp_messages defaults to empty
    admin_supabase.set_table_default('whatsapp_messages', [])
    admin_supabase.set_table_default('store_items', [])

    headers = {'Authorization': 'Bearer fake-token'}
    resp = client.post('/api/admin/ml/train', json={'epochs': 5, 'lr': 0.1}, headers=headers)
    assert resp.status_code == 200
    data = resp.json
    assert data['status'] == 'success'
    assert 'accuracy' in data['data']
    assert data['data']['samples'] == 4

def test_score_lead_endpoint(client, admin_supabase):
    lead_id = 'lead-123'
    # Mock lead
    admin_supabase.set_table_default('leads', [
        {'id': lead_id, 'status': 'interested', 'contact_count': 2, 'created_at': '2026-06-04T16:16:30Z'}
    ])

    # Mock model weights stored in store_items
    mock_model = {
        'weights': [0.5, -0.1, 0.2, 0.1, 0.0, 0.0, 0.0, 0.0],
        'bias': 0.1,
        'means': [2.0, 5.0, 1.0, 1.0, 0.5, 0.5, 0.5, 0.5],
        'stds': [1.0, 2.0, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5]
    }

    # When query selects store_items, return mock_model
    admin_supabase.set_table_default('store_items', [
        {'name': 'ml_model_weights', 'item_type': 'system_config', 'effect': mock_model}
    ])

    headers = {'Authorization': 'Bearer fake-token'}
    resp = client.post(f'/api/leads/{lead_id}/score-ml', headers=headers)
    assert resp.status_code == 200
    data = resp.json
    assert data['status'] == 'success'
    assert data['data']['lead_id'] == lead_id
    assert 0 <= data['data']['lead_score'] <= 100
