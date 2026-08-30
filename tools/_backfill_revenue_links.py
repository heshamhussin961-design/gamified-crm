# -*- coding: utf-8 -*-
"""
يربط الـ55 قيد إيراد الحالي (يدوي، غير مرتبط) بصفقاتها الحقيقية،
ويصحّح حالة كل قيد لتعكس التحصيل الفعلي بدل الافتراض اليدوي القديم.

المطابقة بالمبلغ. المبالغ المكرّرة (زي 93600 مرتين) بتتطابق بالترتيب
الزمني (created_at) داخل نفس المجموعة — أقرب تسلسل زمني.
"""
import app  # noqa: F401
from core import db

rev = db.table('revenues').select('id, amount, created_at, transaction_id').execute().data or []
tx = db.table('transactions').select(
    'id, commission_amount, lead_id, payment_status, created_at').execute().data or []

def key(a):
    return round(float(a or 0), 2)

from collections import defaultdict
rev_by_amt = defaultdict(list)
for r in rev:
    if r.get('transaction_id'):
        continue  # مرتبط خلاص، تخطّاه
    rev_by_amt[key(r['amount'])].append(r)
tx_by_amt = defaultdict(list)
for t in tx:
    tx_by_amt[key(t['commission_amount'])].append(t)

for lst in rev_by_amt.values():
    lst.sort(key=lambda r: r.get('created_at') or '')
for lst in tx_by_amt.values():
    lst.sort(key=lambda t: t.get('created_at') or '')

linked = skipped_mismatch = 0
for amt, revs in rev_by_amt.items():
    txns = tx_by_amt.get(amt, [])
    if len(txns) != len(revs):
        print('⚠️ عدم تطابق على المبلغ %.2f: %d إيراد مقابل %d صفقة — اتخطّى' %
              (amt, len(revs), len(txns)))
        skipped_mismatch += len(revs)
        continue
    for r, t in zip(revs, txns):
        collected = t.get('payment_status') == 'collected'
        db.table('revenues').update({
            'transaction_id': t['id'],
            'lead_id': t.get('lead_id'),
            'status': 'paid' if collected else 'pending',
        }).eq('id', r['id']).execute()
        linked += 1

print('اترابط: %d | اتخطّى (عدم تطابق): %d' % (linked, skipped_mismatch))

after = db.table('revenues').select('status,transaction_id').execute().data or []
print('بعد الربط — الحالات:', {
    s: sum(1 for a in after if a.get('status') == s)
    for s in set(a.get('status') for a in after)
})
print('مرتبط بصفقة:', sum(1 for a in after if a.get('transaction_id')), '/', len(after))
