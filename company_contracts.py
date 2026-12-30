"""Owner-only, deterministic unsigned staff contracts; no model or external sending."""
import hashlib
import os
from pathlib import Path
import re
import uuid
from psycopg2.extras import Json, RealDictCursor
from company_workflow_store import connection, actor_role
from company_workflows import WorkflowError

KIND = 'employee_contract_drafts'
VERSION = 'staff-commission-50-before-expenses-v3'


def enabled(org):
    return os.getenv('STAFF_CONTRACTS_ENABLED') == '1' and bool(org) and str(org) == os.getenv('DEFAULT_ORG_ID')


def intent(text):
    text = re.sub('[\u064b-\u065f\u0670]', '', text or '')
    if re.search(r"لا\s+تعمل|متعملش|ما\s+تعملش|بدون\s+عقود|اشرح|معنى|do\s+not|don['’]?t|explain", text, re.I):
        return False
    return bool(re.search(r'(اعمل|اعملي|جهز|جهزي|أنشئ|انشئ|عايز|create|make|prepare|draft).{0,70}(عقد|عقود|contracts?|agreements?)', text, re.I))


def clauses(company, employee, kind):
    ar_kind = 'دوام جزئي' if kind == 'part_time' else 'عمل مستقل'
    en_kind = 'Part-time' if kind == 'part_time' else 'Freelance'
    return {'ar': [
        'مسودة غير موقعة — اتفاق عمولة / ' + ar_kind,
        'الطرف الأول: ' + company + ' — الطرف الثاني: ' + employee,
        'نطاق العمل: خدمات المبيعات العقارية ومتابعة العملاء وتسجيل نشاطهم في نظام الشركة. يتفق الطرفان كتابة على ساعات العمل والمسؤوليات المحددة.',
        'لا يوجد راتب ثابت متفق عليه في هذه المسودة. يستحق الطرف الثاني 50% من عمولة الصفقة التي تحصلها الشركة فعليا قبل خصم أي مصاريف. وتكون نسبة 50% المتبقية للشركة. لا تخصم مصروفات الشركة من أساس احتساب حصة الطرف الثاني.',
        'يثبت استلام عمولة الصفقة بسجل مالي ومستند مؤيد. موعد سداد حصة الطرف الثاني وآلية معالجة إلغاء الصفقة أو رد العمولة يتفق عليهما كتابة قبل التوقيع.',
        'تحفظ بيانات العملاء والمتابعات والصفقات في نظام الشركة. يلتزم الطرف الثاني بسرية البيانات وعدم مشاركة حسابه أو تقديم وعود أو أسعار غير معتمدة. لا يحق له إلزام الشركة أو تحصيل الأموال دون تفويض مكتوب مستقل.',
        'لا يعد هذا المستند تصريح عمل أو تصريح مزاولة وساطة عقارية، ولا يغني عن التصاريح والعقود الرسمية المطلوبة. لا يتنازل أي طرف عن الحقوق الإلزامية المقررة قانونا؛ ويخضع تصنيف علاقة العمل للمتطلبات القانونية الفعلية.',
        'بيانات تحتاج استكمالا قبل التوقيع: الاسم القانوني المسجل للشركة وصاحب صلاحية التوقيع، تاريخ بدء الاتفاق ومدته، شروط الإنهاء ومواعيد تسوية العمولة. لا تمثل الفراغات اتفاقا على إسقاط أي حق.',
        'يوقع الطرفان فقط بعد مراجعة البيانات والبنود النهائية. تحتفظ الشركة بالنسخ السابقة ولا تعتبر هذه المسودة عقدا موقعا أو مرسلا تلقائيا.',
        'عن الشركة: __________________  الطرف الثاني: __________________',
        'التاريخ: __________________  التوقيعات: __________________',
    ], 'en': [
        'UNSIGNED DRAFT — Commission agreement / ' + en_kind,
        'First party: ' + company + ' — Second party: ' + employee,
        'Scope: real-estate sales services, client follow-up and recording activities in the company CRM. Specific duties and working hours must be agreed in writing.',
        'No fixed salary is agreed in this draft. The second party receives 50% of transaction commission actually collected by the company BEFORE any expense deduction. The remaining 50% belongs to the company. Company expenses must not reduce the base used to calculate the second party share.',
        'Receipt of transaction commission must be supported by financial records. Payment timing and treatment of cancelled transactions or refunded commission must be agreed in writing before signature.',
        'Client, follow-up and transaction records remain in the company CRM. The second party must protect confidential data, keep their account private and avoid unapproved prices or promises. Binding the company or collecting money requires separate written authority.',
        'This document is not a work permit or real-estate brokerage permit and does not replace required official permits or contracts. Neither party waives mandatory statutory rights. Classification of the working relationship remains subject to applicable legal requirements.',
        'Complete before signing: registered legal company name and authorised signatory, commencement date, duration, termination terms and commission settlement dates. Missing terms do not waive any rights.',
        'Sign only after review of final details and terms. Previous versions are retained. This draft is neither signed nor automatically sent.',
        'For the company: __________________  Second party: __________________',
        'Date: __________________  Signatures: __________________',
    ]}


def render_pdf(company, employee, kind):
    from fpdf import FPDF
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=16)
    pdf.set_margins(17, 16, 17)
    pdf.add_font('Noto', fname=str(Path(__file__).parent / 'assets/fonts/NotoSansArabic.ttf'))
    pdf.set_title('Unsigned staff commission agreement')
    for language, paragraphs in clauses(company, employee, kind).items():
        pdf.add_page()
        pdf.set_text_shaping(True, direction='rtl' if language == 'ar' else 'ltr')
        pdf.set_font('Noto', size=10)
        for i, paragraph in enumerate(paragraphs):
            pdf.set_font('Noto', size=13 if i == 0 else 10)
            pdf.multi_cell(0, 6, text=paragraph, align='R' if language == 'ar' else 'L', new_x='LMARGIN', new_y='NEXT')
            pdf.ln(3)
    return bytes(pdf.output())


def _owner(role):
    if role != 'owner':
        raise WorkflowError('إنشاء عقود الموظفين متاح للمالك فقط', 403)


def public(row, role):
    _owner(role)
    return {k: row.get(k) for k in ('id', 'persona', 'kind', 'defaults', 'status', 'result')}


def prepare(org, actor, persona, action_id, language='ar'):
    if not enabled(org):
        raise WorkflowError('نموذج عقود الموظفين غير مفعل لهذه الشركة', 409)
    with connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as q:
        role = actor_role(q, org, actor)
        _owner(role)
        q.execute("SELECT id,full_name FROM employees WHERE organization_id=%s AND is_active AND role::text='sales_agent' ORDER BY full_name", (org,))
        staff = [{'id': str(e['id']), 'name': e['full_name']} for e in q.fetchall()]
        defaults = {'employees': staff, 'contract_type': 'part_time'}
        q.execute('''INSERT INTO company_chat_actions(organization_id,actor_id,id,persona,kind,defaults)
          VALUES(%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING''', (org, actor, action_id, persona, KIND, Json(defaults)))
        q.execute('SELECT * FROM company_chat_actions WHERE organization_id=%s AND actor_id=%s AND id=%s', (org, actor, action_id))
        row = q.fetchone()
        if not row or row['kind'] != KIND or row['persona'] != persona:
            raise WorkflowError('معرف الإجراء مستخدم في طلب آخر', 409)
        value = public(dict(row), role)
        value['id'] = str(value['id'])
    return {'reply': 'Select the staff and contract type below. Each unsigned PDF will be attached to its employee profile. No licence number and no automatic sending.' if language == 'en' else 'اختار الموظفين ونوع العقد هنا. هيتحفظ PDF مسودة باسم كل واحد في ملفه، بعمولة ٥٠٪ قبل المصاريف ومن غير رقم الرخصة أو إرسال تلقائي.', 'action': value, 'cost_usd': 0}


def execute(org, actor, action_id, payload):
    if not enabled(org):
        raise WorkflowError('نموذج عقود الموظفين غير مفعل لهذه الشركة', 409)
    if not isinstance(payload, dict) or set(payload) != {'employee_ids', 'contract_type'}:
        raise WorkflowError('اختار الموظفين ونوع العقد')
    kind = payload['contract_type']
    ids = payload['employee_ids']
    if kind not in ('part_time', 'freelance') or not isinstance(ids, list) or not 1 <= len(ids) <= 50:
        raise WorkflowError('اختار من 1 إلى 50 موظفا ونوع عقد صحيح')
    try:
        ids = sorted({str(uuid.UUID(i)) for i in ids})
    except (ValueError, TypeError, AttributeError):
        raise WorkflowError('معرف موظف غير صحيح') from None
    from company_identity import public_identity
    import storage_local
    company = public_identity()['company_name']
    root = Path(storage_local.FILE_STORAGE_PATH) / 'documents'
    root.mkdir(parents=True, exist_ok=True)
    with connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as q:
        role = actor_role(q, org, actor)
        _owner(role)
        q.execute('SELECT * FROM company_chat_actions WHERE organization_id=%s AND actor_id=%s AND id=%s FOR UPDATE', (org, actor, action_id))
        row = q.fetchone()
        if not row or row['kind'] != KIND:
            raise WorkflowError('طلب العقود غير موجود', 404)
        if row['status'] != 'draft':
            return {**public(dict(row), role), 'id': str(row['id']), 'replayed': True}
        q.execute('SELECT id,full_name FROM employees WHERE organization_id=%s AND id=ANY(%s::uuid[]) AND is_active ORDER BY full_name', (org, ids))
        staff = q.fetchall()
        if len(staff) != len(ids) or any(not str(e['full_name'] or '').strip() for e in staff):
            raise WorkflowError('موظف غير نشط أو اسمه ناقص أو خارج الشركة', 409)
        docs = []
        for employee in staff:
            # Deterministic identity prevents duplicate attachment after lost HTTP responses.
            doc_id = str(uuid.uuid5(uuid.UUID(action_id), str(org) + str(employee['id'])))
            name = 'staff-draft-' + doc_id + '.pdf'
            data = render_pdf(company, employee['full_name'], kind)
            path = root / name
            tmp = root / (name + '.tmp')
            tmp.write_bytes(data)
            # Same storage permissions as uploaded PDFs; authenticated /files gate
            # authorizes delivery, including the separate nginx reader process.
            os.chmod(tmp, 0o644)
            os.replace(tmp, path)
            metadata = {'template': VERSION, 'unsigned': True, 'contract_type': kind,
                        'commission_pct': 50, 'basis': 'collected_commission_before_expenses',
                        'fixed_salary': False, 'action_id': str(action_id), 'sha256': hashlib.sha256(data).hexdigest()}
            q.execute('''INSERT INTO documents(id,organization_id,title,file_url,file_name,file_size,mime_type,
              entity_type,entity_id,category,uploaded_by,metadata)
              VALUES(%s,%s,%s,%s,%s,%s,'application/pdf','employee',%s,'contract',%s,%s)''',
              (doc_id, org, 'Unsigned commission draft — ' + employee['full_name'],
               storage_local.FILE_STORAGE_URL.rstrip('/') + '/documents/' + name, name, len(data), employee['id'], actor, Json(metadata)))
            docs.append({'id': doc_id, 'employee_id': str(employee['id']), 'name': employee['full_name']})
        result = {'documents': docs, 'unsigned': True, 'sent': False, 'template': VERSION,
                  'message': 'اتحفظت مسودات العقود في ملفات الموظفين؛ لم يتم التوقيع أو الإرسال'}
        q.execute("UPDATE company_chat_actions SET status='succeeded',result=%s,updated_at=now() WHERE organization_id=%s AND actor_id=%s AND id=%s RETURNING *", (Json(result), org, actor, action_id))
        saved = dict(q.fetchone())
        q.execute('''INSERT INTO company_chat_messages(organization_id,actor_id,persona,request_id,message)
          VALUES(%s,%s,%s,%s,%s)''', (org, actor, row['persona'], action_id, Json({'role': 'assistant', 'content': result['message'], 'action': {**public(saved, role), 'id': str(action_id)}})))
    return {**public(saved, role), 'id': str(action_id)}
