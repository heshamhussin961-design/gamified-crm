"""تشغيل مسار الاستيراد فعليًا بملف إكسل حقيقي."""
import io, sys
sys.path.insert(0, '.')

def test_import(client, admin_supabase):
    data = open('/tmp/test_leads.xlsx','rb').read()
    r = client.post('/api/leads/import',
        data={'file': (io.BytesIO(data), 'leads.xlsx')},
        content_type='multipart/form-data',
        headers={'Authorization': 'Bearer t'})
    print('STATUS:', r.status_code)
    print('BODY:', r.get_data(as_text=True)[:700])
    assert r.status_code == 200, r.get_data(as_text=True)[:500]
