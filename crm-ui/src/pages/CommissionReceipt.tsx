import { useRef, useState } from 'react';
import { Alert, App, Button, Drawer, Input, Space } from 'antd';
import { api } from '../api';
import { collectedCommission } from './transactionData';
import { money } from '../hooks';
import { t } from '../i18n';

export type ReceiptIssue = 'conflict' | 'unconfirmed' | 'duplicate' | 'pending' | 'duplicate-pending' | 'not-found';
type Receipt = { reference: string; duplicate: boolean; revenue_synced: boolean };
const notices: Record<ReceiptIssue, string> = {
  'not-found': t('لم يتم العثور على الإيصال لهذه الصفقة. تحقق من المرجع.'),
  conflict: t('تغيّر الرصيد. راجع آخر تحصيل قبل تسجيل دفعة أخرى.'),
  unconfirmed: t('تعذّر تأكيد الدفعة. قد تكون سُجّلت بالفعل. راجع الرصيد قبل تكرارها.'),
  duplicate: t('الإيصال مسجّل من قبل. لم يُضف المبلغ مرة أخرى.'),
  pending: t('تم تسجيل الدفعة. ترحيل الإيراد قيد المراجعة. لا تسجّل الدفعة مرة أخرى.'),
  'duplicate-pending': t('الإيصال مسجّل من قبل. لم يُضف المبلغ مرة أخرى. ترحيل الإيراد قيد المراجعة.'),
};
type Transaction = {
  id: string; commission_amount: string | number | null; collected_amount: string | number | null;
  payment_status?: string; property_title?: string; listings?: { title?: string };
};

// Decimal text only. Never round an invalid amount into a different payment.
function cents(value: unknown): number | null {
  if (typeof value !== 'string' && typeof value !== 'number') return null;
  const raw = String(value).trim().replace(/[٠-٩]/g, digit => String(digit.charCodeAt(0) - 1632)).replace(/[٫,]/, '.');
  if (!/^(?:\d+(?:\.\d{1,2})?|\.\d{1,2})$/.test(raw)) return null;
  const [whole, fraction = ''] = raw.split('.');
  const amount = Number(whole + fraction.padEnd(2, '0'));
  return Number.isSafeInteger(amount) && amount <= 999_999_999_999_999 ? amount : null;
}

function decimal(amount: number) {
  return String(Math.floor(amount / 100)) + '.' + String(amount % 100).padStart(2, '0');
}

function balance(txn: Transaction) {
  const [recorded] = collectedCommission(txn);
  const previous = cents(recorded === null ? 0 : recorded);
  const commission = cents(txn.commission_amount);
  if (txn.payment_status === 'cancelled' || commission == null || previous == null || previous > commission) return null;
  return { previous, commission, remaining: commission - previous };
}

// A new GET key after a disputed write cannot reuse a pre-write in-flight GET.
// Keep the warning if the drawer is closed and the same transaction is reopened.
export function useReceiptReview() {
  const [issues, setIssues] = useState<Map<string, ReceiptIssue>>(() => new Map());
  const [revision, setRevision] = useState(0);
  const refresh = () => setRevision(n => n + 1);
  return {
    suffix: revision ? '&receipt_review=' + revision : '',
    reason: (id: string) => issues.get(id),
    flag: (id: string, reason: ReceiptIssue) => {
      setIssues(current => new Map(current).set(id, reason));
      refresh();
    },
    clear: (id: string) => setIssues(current => {
      const next = new Map(current);
      next.delete(id);
      return next;
    }),
    refresh,
  };
}

export function ReviewBalance({ reason, fresh, loading, close, refresh, accept }: {
  reason: ReceiptIssue; fresh?: Transaction; loading: boolean; close: () => void;
  refresh: () => void; accept: (txn: Transaction) => void;
}) {
  const value = fresh && balance(fresh);
  return <Drawer open onClose={close} width={520} title={t('مراجعة التحصيل')}>
    <div className="receipt-review" role="alert">
      <Alert showIcon type={reason === 'duplicate' ? 'info' : 'warning'} message={notices[reason]} />
      {fresh && value ? <>
        <h3>{fresh.property_title || fresh.listings?.title || t('تحصيل دفعة')}</h3>
        <p>{t('المحصّل من العمولة')} · {t('{0} من {1}', money(value.previous / 100), money(value.commission / 100))}</p>
        <p>{t('المتبقي من العمولة')} · {money(value.remaining / 100)}</p>
        <Button onClick={() => accept(fresh)}>{t('راجعت الرصيد')}</Button>
      </> : <>
        <p>{loading ? t('جاري التحميل…') : t('تعذّر تحديث الرصيد. أعد تحميل البيانات أولًا.')}</p>
        {!loading && <Button onClick={refresh}>{t('إعادة المحاولة')}</Button>}
      </>}
    </div>
  </Drawer>;
}

export function CommissionReceipt({ txn, busy, onPending, onReview, onDone }: {
  txn: Transaction; busy: boolean; onPending: (waiting: boolean) => void;
  onReview: (reason: ReceiptIssue) => void; onDone: () => void;
}) {
  const { message } = App.useApp();
  const [draft, setDraft] = useState('');
  const [external, setExternal] = useState('');
  // Check ASCII before uppercasing so Unicode expansions cannot alias an existing receipt.
  const raw = external.trim();
  const reference = /^[A-Za-z0-9][A-Za-z0-9._/-]{2,63}$/.test(raw) ? raw.toUpperCase() : '';
  const sending = useRef(false);
  const funds = balance(txn);
  const amount = cents(draft);
  const validAmount = funds && amount != null && amount > 0 && amount <= funds.remaining;
  const canReconcile = !!funds?.previous && !draft.trim();
  const submit = async (reconcile = false) => {
    if (!reference || !funds || busy || sending.current) return;
    if (reconcile ? !canReconcile : !validAmount) return;
    const payment = reconcile ? 0 : amount!;

    sending.current = true;
    onPending(true);
    try {
      const response = await api<{ transaction: Transaction; receipt: Receipt }>('/api/transactions/' + txn.id + '/collect', {
        method: 'POST',
        body: reconcile ? { receipt_reference: reference, reconcile_only: true } :
          { receipt_reference: reference, amount: decimal(payment), add_to_previous: true, expected_collected_amount: decimal(funds.previous) },
      });
      const row = response?.transaction;
      const receipt = response?.receipt;
      const total = cents(row?.collected_amount);
      if (row?.id !== txn.id || receipt?.reference !== reference ||
          typeof receipt.duplicate !== 'boolean' || typeof receipt.revenue_synced !== 'boolean' ||
          total == null || total > funds.commission ||
          (reconcile && !receipt.duplicate) ||
          (receipt.duplicate ? total < Math.max(funds.previous, payment) : total !== funds.previous + payment)) {
        onReview('unconfirmed');
        return;
      }
      if (receipt.duplicate) {
        onReview(receipt.revenue_synced ? 'duplicate' : 'duplicate-pending');
        return;
      }
      if (!receipt.revenue_synced) {
        onReview('pending');
        return;
      }
    } catch (error) {
      const status = (error as { status?: number })?.status;
      onReview(status === 409 ? 'conflict' : reconcile && status === 404 ? 'not-found' : 'unconfirmed');
      return;
    } finally {
      onPending(false);
    }
    message.success(t('الدفعة اتسجّلت ✅'));
    onDone();
  };
  return <div style={{ marginTop: 16 }}>
    <b>{t('تحصيل دفعة')}</b>
    <div>{t('المتبقي من العمولة')} · {funds ? money(funds.remaining / 100) : '—'}</div>
    <label style={{ display: 'block', marginTop: 10 }}>
      {t('مرجع الإيصال الخارجي')}
      <Input value={external} onChange={e => setExternal(e.target.value)} onPressEnter={() => void submit()}
        dir="ltr" inputMode="text" autoComplete="off" spellCheck={false} required
        aria-label={t('مرجع الإيصال الخارجي')} aria-describedby="receipt-hint"
        aria-invalid={!!external && !reference} disabled={busy || !funds || (!funds.remaining && !funds.previous)} />
    </label>
    <div id="receipt-hint" aria-live="polite" style={{ fontSize: 13, marginBlock: 6 }}>
      {external && !reference
        ? t('اكتب من 3 إلى 64 رمزًا. ابدأ بحرف إنجليزي أو رقم. المسموح A-Z، 0-9، . _ / -')
        : t('استخدم رقم الإيصال الأصلي نفسه عند إعادة المحاولة.')}
    </div>
    <Space.Compact style={{ width: '100%', marginTop: 6 }}>
      <Input inputMode="decimal" dir="ltr" value={draft} disabled={busy || !funds?.remaining}
        aria-label={t('المبلغ اللي اتدفع')} placeholder={t('المبلغ اللي اتدفع')}
        aria-invalid={!!draft && !validAmount} onChange={e => setDraft(e.target.value)} onPressEnter={() => void submit()} />
      <Button type="primary" loading={busy} disabled={!reference || !validAmount || busy} onClick={() => void submit()}>{t('سجّل')}</Button>
    </Space.Compact>
    {!!funds?.previous && <div style={{ marginBlock: 10 }}>
      <Button disabled={busy || !reference || !canReconcile} onClick={() => void submit(true)}>
        {t('تسوية إيصال مسجّل')}
      </Button>
      <div style={{ fontSize: 13, marginTop: 4 }}>
        {t('لإعادة ترحيل الإيراد فقط، اكتب مرجع الإيصال واترك المبلغ فارغًا. لن تُسجّل دفعة جديدة.')}
      </div>
    </div>}
    <div aria-live="polite">
      {!funds ? t('تعذّر تحديد رصيد العمولة.') : !!draft && !validAmount &&
        t('أدخل مبلغًا موجبًا لا يتجاوز المتبقي وبحد أقصى منزلتين عشريتين.')}
    </div>
  </div>;
}
