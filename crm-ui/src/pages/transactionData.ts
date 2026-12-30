import { api } from '../api';
import { t } from '../i18n';

export const DEAL_SIZE = 25;
interface DealPage {
  page: number;
  per_page: number;
  total: number;
  transactions: any[];
  summary: { total_count: number; total_amount: number; total_commission: number; pending_count: number };
}

export function dealPath(page: number, type: string, status?: string) {
  const query = new URLSearchParams({page: String(page), per_page: String(DEAL_SIZE)});
  if (type) query.set('type', type);
  if (status) query.set('status', status);
  return '/api/transactions?' + query;
}

export async function readDeals(path: string): Promise<DealPage> {
  const q = new URLSearchParams(path.split('?')[1]);
  const page = Number(q.get('page'));
  const response = await api<DealPage>(path);
  const { total, transactions: rows, summary } = response || {};
  const expected = Math.max(0, Math.min(DEAL_SIZE, total - (page - 1) * DEAL_SIZE));
  if (!Number.isSafeInteger(total) || total < 0 || response.page !== page || response.per_page !== DEAL_SIZE ||
      !Array.isArray(rows) || rows.length !== expected || summary?.total_count !== rows.length ||
      !Number.isFinite(summary.total_amount) || !Number.isFinite(summary.total_commission) ||
      rows.some(row => row?.id == null || (q.has('type') && row.type !== q.get('type')) ||
        (q.has('status') && row.status !== q.get('status'))) ||
      new Set(rows.map(row => String(row.id))).size !== rows.length ||
      summary.pending_count !== rows.filter(row => row.status === 'pending').length) {
    throw new Error(t('تعذر تحميل الصفقات'));
  }
  return response;
}

// /collect settles agency commission, not the property's sale or rental price.
type Amount = number | string | null;
export function collectedCommission(txn: {collected_amount?: Amount; commission_amount?: Amount; payment_status?: string}) {
  // Legacy settled rows can have a null or zero balance. Mirror transaction_finance.recorded.
  const amount = txn.collected_amount;
  const missing = amount == null || (String(amount).trim() !== '' && Number(amount) === 0);
  const received = txn.payment_status === 'collected' && missing ? txn.commission_amount : amount;
  return [received, txn.commission_amount] as const;
}
