"""
تعديل الليد — الفرق بين «غيّر الاسم» و«حوّل الليد لحد تاني».

⚠️ الاختبارات دي اتكتبت بعد بق حقيقي كلّف مندوب أسبوعين:

فورم تعديل الليد بيبعت `assigned_to` في **كل** طلب. المندوب مالوش
صلاحية على /api/admin/employees، فقايمة الموظفين عنده بتفضل فاضية
والقيمة بتخرج `null`. الفحص القديم كان بيقول «فيه assigned_to في
الطلب؟ يبقى إعادة تعيين → 403 للأدمن بس» — فكل مرة المندوب يصلّح
حرف في اسم عميل، بيطلعله «إعادة تعيين الليد للأدمن أو المانيجر».

الرسالة بتتكلم عن حاجة مالهاش أي علاقة باللي هو عمله، فمحدش ربطها
بالتعديل. القاعدة اللي الاختبارات دي بتحرسها:

    الفحص على «هل الموظف اتغيّر فعلاً؟» — مش على «هل المفتاح موجود؟»
"""

ME = 'test-user-id'
OTHER = 'other-employee-id'


def _auth():
    return {'Authorization': 'Bearer fake-token'}


def _as_agent(fake):
    fake.set_table_default('employees', {'role': 'sales_agent', 'id': ME})


# ══════════════════════════════════════════════════════════════
#  المندوب
# ══════════════════════════════════════════════════════════════

def test_agent_can_rename_lead_even_when_form_sends_null_assignee(client, fake_supabase):
    """الحالة اللي كانت بتكسر: الفورم بيبعت assigned_to=None مع الاسم."""
    _as_agent(fake_supabase)
    res = client.patch('/api/leads/L1',
                       json={'name': 'اسم جديد', 'assigned_to': None},
                       headers=_auth())
    assert res.status_code == 200, res.data


def test_agent_can_edit_when_assignee_unchanged(client, fake_supabase):
    """بعت نفس الموظف الحالي = مش إعادة تعيين."""
    fake_supabase.set_table_default('employees', {'role': 'sales_agent', 'id': ME})
    fake_supabase.set_table_default('leads', {'assigned_to': ME})
    res = client.patch('/api/leads/L1',
                       json={'name': 'اسم', 'assigned_to': ME},
                       headers=_auth())
    assert res.status_code == 200, res.data


def test_agent_still_blocked_from_real_reassignment(client, fake_supabase):
    """
    الحماية الأصلية لسه مكانها — ودي أهم حالة في الملف.

    من غيرها المندوب يبعت assigned_to بتاعه على ليد شريكه وياخده،
    والعمولة والـXP معاه.
    """
    fake_supabase.set_table_default('employees', {'role': 'sales_agent', 'id': ME})
    fake_supabase.set_table_default('leads', {'assigned_to': OTHER})
    res = client.patch('/api/leads/L1',
                       json={'name': 'اسم', 'assigned_to': ME},
                       headers=_auth())
    assert res.status_code == 403
    assert 'تحويل' in res.get_json()['message']


def test_null_assignee_never_unassigns_the_lead(client, fake_supabase):
    """
    `assigned_to: null` مابيوصلش القاعدة أبدًا.

    حتى لو الصلاحية سمحت، القيمة دي معناها «شيل الليد من صاحبه» —
    والمندوب كان هيفقد الليد وهو بيصلّح حرف في الاسم.
    """
    fake_supabase.set_table_default('employees', {'role': 'admin', 'id': ME})
    fake_supabase.set_table_default('leads', {'assigned_to': OTHER})
    client.patch('/api/leads/L1',
                 json={'name': 'اسم', 'assigned_to': None}, headers=_auth())
    writes = [c for c in fake_supabase.calls()
              if c.get('op') == 'update' and isinstance(c.get('data'), dict)]
    assert writes, 'المفروض التعديل يتكتب'
    assert all('assigned_to' not in w['data'] for w in writes), \
        'assigned_to الفاضية وصلت القاعدة — الليد كان هيتشال من صاحبه'


# ══════════════════════════════════════════════════════════════
#  الأدمن
# ══════════════════════════════════════════════════════════════

def test_admin_can_actually_reassign(client, admin_supabase):
    admin_supabase.set_table_default('leads', {'assigned_to': OTHER})
    res = client.patch('/api/leads/L1',
                       json={'assigned_to': ME}, headers=_auth())
    assert res.status_code == 200, res.data
