import { isEn, t } from './i18n';
import { useCallback, useEffect, useState } from 'react';
import { Alert, App, Card, Col, Row, Skeleton, Statistic, Typography } from 'antd';
import dayjs from 'dayjs';
import relativeTime from 'dayjs/plugin/relativeTime';
import 'dayjs/locale/ar';
import { api } from './api';

dayjs.extend(relativeTime);
dayjs.locale(isEn ? 'en' : 'ar');

/**
 * GET واحد + إعادة تحميل. `path = null` = استنى.
 * `poll`: تحديث تلقائي كل كذا ms — بس والصفحة ظاهرة، ومن غير ما يمسح اللي معروض
 * (نفس فكرة AUTO_REFRESH_VIEWS في الواجهة القديمة: ٤٥ ثانية).
 */
export function useApi<T = any>(path: string | null, deps: unknown[] = [], opts: { poll?: number } = {}) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const reload = useCallback(async () => {
    if (!path) return;
    setLoading(true);
    setError('');
    try {
      setData(await api<T>(path));
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, ...deps]);
  useEffect(() => { reload(); }, [reload]);
  useEffect(() => {
    if (!opts.poll || !path) return;
    const t = setInterval(async () => {
      if (document.hidden) return;
      try { setData(await api<T>(path)); } catch { /* التحديث الصامت مايبوّظش الشاشة */ }
    }, opts.poll);
    return () => clearInterval(t);
  }, [path, opts.poll]);
  return { data, error, loading, reload, setData };
}

/** تنفيذ أمر (POST/PATCH/DELETE) برسالة نجاح/فشل. */
export function useAction() {
  const { message } = App.useApp();
  const [busy, setBusy] = useState(false);
  const run = async (fn: () => Promise<unknown>, ok?: string, after?: () => unknown) => {
    setBusy(true);
    try {
      await fn();
      if (ok) message.success(ok);
      await after?.();
      return true;
    } catch (e: any) {
      message.error(e.message || t('حصلت مشكلة'));
      return false;
    } finally {
      setBusy(false);
    }
  };
  return { run, busy };
}

export const POLL = 45000;

export const money = (v: unknown) =>
  v == null || v === '' ? '—' : `${Number(v).toLocaleString('en-US', { maximumFractionDigits: 2 })} ${t('د.إ')}`;
export const dt = (v?: string) => (v ? dayjs(v).format('D MMM YYYY — h:mm a') : '—');
export const d = (v?: string) => (v ? dayjs(v).format('D MMM YYYY') : '—');
export const ago = (v?: string) => (v ? dayjs(v).fromNow() : '—');

export function PageTitle({ title, sub, extra }: { title: string; sub?: string; extra?: React.ReactNode }) {
  return (
    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 12, flexWrap: 'wrap', marginBottom: 16 }}>
      <div>
        <Typography.Title level={3} style={{ margin: 0 }}>{title}</Typography.Title>
        {sub && <Typography.Text type="secondary">{sub}</Typography.Text>}
      </div>
      {extra}
    </div>
  );
}

export function Err({ error }: { error?: string }) {
  return error ? <Alert type="error" showIcon message={error} style={{ marginBottom: 16 }} /> : null;
}

export function Kpis({ items, loading }: { items: [string, React.ReactNode][]; loading?: boolean }) {
  return (
    <Row gutter={[16, 16]} style={{ marginBottom: 16 }}>
      {items.map(([t, v]) => (
        <Col xs={12} md={Math.max(6, Math.floor(24 / items.length))} key={t}>
          <Card className="kpi">{loading ? <Skeleton active paragraph={false} /> : <Statistic title={t} value={v as any ?? '—'} />}</Card>
        </Col>
      ))}
    </Row>
  );
}

/** تحميل بيانات كـCSV (بـBOM عشان إكسل يقرا العربي). */
export function downloadCsv(name: string, headers: string[], rows: unknown[][]) {
  const esc = (x: unknown) => `"${String(x ?? '').replace(/"/g, '""')}"`;
  const csv = '﻿' + [headers, ...rows].map((r) => r.map(esc).join(',')).join('\n');
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }));
  a.download = name + '.csv';
  a.click();
  URL.revokeObjectURL(a.href);
}
