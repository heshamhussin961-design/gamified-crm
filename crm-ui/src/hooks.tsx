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


/**
 * تقرير PDF: جدول مرتّب بالعربي بيتفتح في نافذة الطباعة — «حفظ كـ PDF».
 * من غير مكتبات (مكتبات الـPDF في المتصفح بتكسّر الحروف العربية).
 */
export function downloadPdf(title: string, sub: string, headers: string[], rows: unknown[][], tags: string[] = []) {
  const e = (v: unknown) => String(v ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c] as string));
  const today = new Date().toLocaleDateString('ar-EG', { year: 'numeric', month: 'long', day: 'numeric' });
  const html = `<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><title>${e(title)}</title><style>
    @page { size: A4 landscape; margin: 12mm; }
    body { font-family: 'Segoe UI', Tahoma, Arial, sans-serif; color: #0F172A; font-size: 11px; margin: 0; }
    .h { background: #0F172A; color: #fff; padding: 12px 16px; border-radius: 8px; display: flex; justify-content: space-between; align-items: center; }
    .h h1 { margin: 0; font-size: 18px; } .h .s { color: #D4AF37; font-size: 12px; margin-top: 2px; }
    .b { font-weight: 800; letter-spacing: 1px; }
    .tags { margin: 10px 0; } .tags span { display: inline-block; background: #F1F5F9; border-radius: 10px; padding: 2px 8px; margin: 0 0 4px 6px; }
    table { width: 100%; border-collapse: collapse; margin-top: 8px; }
    th { background: #F1F5F9; text-align: right; padding: 6px; border-bottom: 2px solid #CBD5E1; }
    td { padding: 5px 6px; border-bottom: 1px solid #E2E8F0; vertical-align: top; }
    tr:nth-child(even) td { background: #FAFAFA; } thead { display: table-header-group; }
    .f { margin-top: 10px; color: #94A3B8; font-size: 10px; text-align: center; }
  </style></head><body>
    <div class="h"><div><h1>${e(title)}</h1><div class="s">${e(sub)} · ${e(today)} · ${rows.length} صف</div></div><div class="b">AL SAEB</div></div>
    ${tags.length ? `<div class="tags">${tags.map((x) => `<span>${e(x)}</span>`).join('')}</div>` : ''}
    <table><thead><tr>${headers.map((h) => `<th>${e(h)}</th>`).join('')}</tr></thead>
    <tbody>${rows.map((r) => `<tr>${r.map((v) => `<td>${e(v)}</td>`).join('')}</tr>`).join('')}</tbody></table>
    <div class="f">AL SAEB CRM</div></body></html>`;
  const f = document.createElement('iframe');
  f.style.cssText = 'position:fixed;right:0;bottom:0;width:0;height:0;border:0';
  document.body.appendChild(f);
  const d = f.contentDocument!;
  d.open(); d.write(html); d.close();
  setTimeout(() => {
    f.contentWindow!.focus();
    f.contentWindow!.print();
    setTimeout(() => f.remove(), 60000);
  }, 300);
}
