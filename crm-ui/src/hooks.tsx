import { companyBrand } from './companyBrand';
import { isEn, t } from './i18n';
import { useCallback, useEffect, useState } from 'react';
import { Alert, App, Card, Col, Row, Skeleton, Statistic, Typography } from 'antd';
import dayjs from 'dayjs';
import relativeTime from 'dayjs/plugin/relativeTime';
import 'dayjs/locale/ar';
import { api } from './api';
import { type Topic, useLive } from './live';
import { isNativeApp } from './native';
import { EXPENSE_CAT, PAY_METHOD, PAY_STATUS, REVENUE_CAT, ROLE, SERVICE, TXN_STATUS, TXN_TYPE } from './labels';

dayjs.extend(relativeTime);
dayjs.locale(isEn ? 'en' : 'ar');

/**
 * GET واحد + إعادة تحميل. `path = null` = استنى.
 * `poll`: تحديث تلقائي كل كذا ms — بس والصفحة ظاهرة، ومن غير ما يمسح اللي معروض
 * (نفس فكرة AUTO_REFRESH_VIEWS في الواجهة القديمة: ٤٥ ثانية).
 * `live`: مواضيع /api/live — الشاشة بتتحدّث خلال ثواني لما حاجة تتغيّر فعلاً،
 * والـpoll بيبقى احتياطي أبطأ (×٤) لو /api/live وقع.
 */
export function useApi<T = any>(path: string | null, deps: unknown[] = [], opts: { poll?: number; live?: Topic[] } = {}) {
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
  const silent = useCallback(async () => {
    if (!path || document.hidden) return;
    try { setData(await api<T>(path)); } catch { /* التحديث الصامت مايبوّظش الشاشة */ }
  }, [path]);
  useLive(opts.live, silent);
  const every = opts.poll && opts.live?.length ? opts.poll * 4 : opts.poll;
  useEffect(() => {
    if (!every || !path) return;
    const t = setInterval(silent, every);
    return () => clearInterval(t);
  }, [path, every, silent]);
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
// Pin each displayed value: lazy-loaded pro-components can change Day.js's global locale.
export const dateText = (v: string | undefined, format: string) =>
  v ? dayjs(v).locale(isEn ? 'en' : 'ar').format(format) : '—';
export const dt = (v?: string) => dateText(v, 'D MMM YYYY — h:mm a');
export const d = (v?: string) => dateText(v, 'D MMM YYYY');
export const ago = (v?: string) => (v ? dayjs(v).locale(isEn ? 'en' : 'ar').fromNow() : '—');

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
    <Row gutter={[12, 12]} className="kpi-row" style={{ marginBottom: 16 }}>
      {items.map(([t, v]) => (
        <Col xs={12} md={Math.max(6, Math.floor(24 / items.length))} key={t}>
          <Card size="small" className="kpi">{loading ? <Skeleton active paragraph={false} /> : <Statistic title={t} value={v as any ?? '—'} />}</Card>
        </Col>
      ))}
    </Row>
  );
}

/** تحميل بيانات كـCSV (بـBOM عشان إكسل يقرا العربي). */
export function downloadCsv(name: string, headers: string[], rows: unknown[][]) {
  const esc = (x: unknown) => `"${String(x ?? '').replace(/"/g, '""')}"`;
  const csv = '﻿' + [headers, ...rows].map((r) => r.map(esc).join(',')).join('\n');
  // جوه الأبلكيشن الـWebView مابيعرفش ينزّل blob: — التطبيق بيستلم الملف ويفتح «مشاركة»
  if (isNativeApp()) {
    window.ReactNativeWebView!.postMessage(JSON.stringify({ type: 'download', name: name + '.csv', data: csv }));
    return;
  }
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }));
  a.download = name + '.csv';
  a.click();
  // مش فورًا: سفاري/فايرفوكس ممكن يلغوا التحميل لو اللينك اتشال في نفس اللحظة
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}


/**
 * تقرير PDF: صفحة عربي مرتّبة بتتفتح في نافذة الطباعة — «حفظ كـ PDF».
 * من غير مكتبات (مكتبات الـPDF في المتصفح بتكسّر الحروف العربية).
 * - القيم الإنجليزي المتخزّنة (subscriptions، outbound_prospect…) بتتترجم.
 * - الأعمدة اللي كلها فاضية بتتشال — كانت بتزق الجدول برّه الصفحة.
 * - عمود المبلغ بيتجمع: مدفوع ومعلّق كل واحد لوحده، مش رقم واحد مخلوط.
 * - التقرير الطويل: ملخص الأول + أول ROW_CAP صف، والباقي في CSV.
 */
const PDF_VAL: Record<string, string> = {
  ...EXPENSE_CAT, ...REVENUE_CAT, ...PAY_METHOD, ...TXN_TYPE, ...SERVICE, ...ROLE,
  ...Object.fromEntries(Object.entries({ ...PAY_STATUS, ...TXN_STATUS }).map(([k, v]) => [k, v.label])),
  outbound_prospect: t('قايمة استهداف'), whatsapp: t('واتساب'), website: t('الموقع'), web: t('الموقع'),
  manual: t('يدوي'), import: t('استيراد'), referral: t('ترشيح'), facebook: 'Facebook', instagram: 'Instagram',
  meta_ads: t('إعلانات ميتا'), google_ads: t('إعلانات جوجل'), property_finder: 'Property Finder', bayut: 'Bayut',
  new: t('جديد'), contacted: t('اتكلمنا معاه'), interested: t('مهتم'), qualified: t('مؤهّل'), won: t('اتقفل ✓'),
  lost: t('خسرناه'), archived: t('مؤرشف'), hot: t('ساخن'), warm: t('دافي'), cold: t('بارد'),
  active: t('شغّال'), inactive: t('موقوف'), true: t('أيوه'), false: t('لا'),
};
const PDF_GOOD = /^(paid|مدفوع|completed|مكتملة|won|approved|active|شغّال|ساخن|hot)/i;
const PDF_WAIT = /^(pending|معلّق|معلق|قيد|warm|دافي)/i;
const PDF_BAD = /^(cancelled|ملغي|ملغية|lost|خسرناه|declined)/i;
const ROW_CAP = 150;

export function downloadPdf(title: string, sub: string, headers: string[], rows: unknown[][], tags: string[] = []) {
  if (isNativeApp()) throw new Error(t('الـPDF بيتعمل من المتصفح أو الكمبيوتر — من جوه الأبلكيشن نزّل CSV'));
  const e = (v: unknown) => String(v ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c] as string));
  const empty = (v: unknown) => v == null || /^\s*(—|-|null|none|)\s*$/i.test(String(v));
  const num = (v: unknown) => Number(String(v ?? '').replace(/,/g, ''));
  const isNum = (v: unknown) => !empty(v) && /^-?[\d,]+(\.\d+)?$/.test(String(v).trim());
  const fmtN = (n: number) => n.toLocaleString('en-US', { maximumFractionDigits: 2 });
  const dateLoc = isEn ? 'en-GB' : 'ar-EG-u-nu-latn';
  const fmtD = (v: unknown) => {
    const d = new Date(String(v));
    return isNaN(+d) ? String(v) : d.toLocaleDateString(dateLoc, { year: 'numeric', month: 'short', day: 'numeric' });
  };
  const tr = (v: unknown) => { const s = String(v ?? '').trim(); return PDF_VAL[s] ?? PDF_VAL[s.toLowerCase()] ?? s; };

  // الأعمدة اللي فيها بيانات بس
  const keep = headers.map((_, i) => i).filter((i) => rows.some((r) => !empty(r[i])));
  const H = keep.map((i) => headers[i]);
  const R = rows.map((r) => keep.map((i) => r[i]));
  const col = (re: RegExp) => H.findIndex((h) => re.test(h));
  const kind = H.map((_, c) => {
    const vals = R.map((r) => r[c]).filter((v) => !empty(v));
    if (vals.length && vals.every((v) => /^\d{4}-\d{2}-\d{2}/.test(String(v)))) return 'date';
    if (vals.length && vals.every(isNum)) return 'num';
    return 'text';
  });
  // الصفحة طولي: مش كل الطابعات/«Microsoft Print to PDF» بتحترم العرضي — كانت بتلف الصفحة جنب
  // عمود قيمه قصيرة (موبايل، إيميل، منطقة) مايتكسرش على سطرين
  const short = H.map((_, c) => R.every((r) => String(r[c] ?? '').length <= 16));
  // عرض كل عمود بنسبة أطول قيمة فيه (بحد أقصى) — الجدول بعرض ثابت = الصفحة، فمفيش عمود يطلع برّه
  // مهما اختلف الخط (ماك كان بيقصّ آخر ٣ أعمدة من الشمال).
  const weight = H.map((h, c) => Math.min(28, Math.max(4, String(h).length,
    ...R.slice(0, 200).map((r) => (kind[c] === 'date' ? 11 : String(tr(r[c]) ?? '').length)))));
  const isPill = (c: number) => /الحالة|status|الجودة|quality|priority|الأولوية/i.test(H[c]);
  H.forEach((_, c) => {
    if (isPill(c)) weight[c] = Math.max(weight[c], 9);
    if (kind[c] === 'num') weight[c] = Math.max(weight[c], 6);
    if (R.slice(0, 50).every((r) => empty(r[c]) || /^\+?[\d\s-]{7,}$/.test(String(r[c]).trim()))) weight[c] = Math.max(weight[c], 15);
  });
  const wsum = weight.reduce((a, b) => a + b, 0);
  const cols = `<colgroup>${weight.map((w) => `<col style="width:${((100 * w) / wsum).toFixed(2)}%">`).join('')}</colgroup>`;
  const statusC = col(/الحالة|status/i);
  const amountC = col(/المبلغ|القيمة|amount|value/i);
  const curC = col(/العملة|currency/i);
  const cur = curC >= 0 ? String(R.find((r) => !empty(r[curC]))?.[curC] ?? '') : '';

  // كروت الأرقام فوق
  const cards: { k: string; v: string; tone?: string }[] = [];
  if (amountC >= 0 && kind[amountC] === 'num') {
    const sum = (f: (r: unknown[]) => boolean) => R.filter(f).reduce((a, r) => a + (num(r[amountC]) || 0), 0);
    const total = sum(() => true);
    cards.push({ k: t('الإجمالي'), v: `${fmtN(total)} ${cur}` });
    if (statusC >= 0) {
      const paid = sum((r) => PDF_GOOD.test(tr(r[statusC])));
      const wait = sum((r) => PDF_WAIT.test(tr(r[statusC])));
      if (paid) cards.push({ k: t('مدفوع'), v: `${fmtN(paid)} ${cur}`, tone: 'good' });
      if (wait) cards.push({ k: t('معلّق (لسه ماتدفعش)'), v: `${fmtN(wait)} ${cur}`, tone: 'wait' });
    }
    tags = tags.filter((x) => !/^(الإجمالي|total)/i.test(x));
  }
  tags.forEach((x) => {
    const m = String(x).split(/:\s*/);
    cards.push(m.length > 1 ? { k: m[0], v: m.slice(1).join(': ') } : { k: '', v: String(x) });
  });

  // ملخص لأعمدة التصنيف (الحالة، المصدر، الجودة…) — مفيد أكتر من ٧٠ صفحة صفوف
  const breakdowns = H.map((h, c) => {
    if (kind[c] !== 'text' || c === 0) return '';
    const counts = new Map<string, number>();
    R.forEach((r) => { if (!empty(r[c])) { const k = tr(r[c]); counts.set(k, (counts.get(k) || 0) + 1); } });
    if (counts.size < 2 || counts.size > 8 || counts.size >= R.length / 2) return '';
    const top = [...counts.entries()].sort((a, b) => b[1] - a[1]);
    const max = top[0][1];
    return `<div class="bd"><h3>${e(h)}</h3>${top.map(([k, n]) => `<div class="bar"><span class="bl">${e(k)}</span>`
      + `<span class="bt"><i style="width:${Math.max(4, (n / max) * 100)}%"></i></span><b>${n}</b></div>`).join('')}</div>`;
  }).filter(Boolean).slice(0, 4);

  const shown = R.slice(0, ROW_CAP);
  const cell = (v: unknown, c: number) => {
    if (empty(v)) return '<td class="mu">—</td>';
    if (kind[c] === 'date') return `<td class="nw">${e(fmtD(v))}</td>`;
    if (kind[c] === 'num') return `<td class="nw n ph">${e(fmtN(num(v)))}</td>`;
    const s = tr(v);
    if (c === statusC || /الجودة|quality|priority|الأولوية/i.test(H[c])) {
      const tone = PDF_GOOD.test(s) ? 'good' : PDF_WAIT.test(s) ? 'wait' : PDF_BAD.test(s) ? 'bad' : '';
      return `<td class="nw"><span class="pill ${tone}">${e(s)}</span></td>`;
    }
    const ltr = /^\+?[\d\s-]{7,}$|@/.test(s) ? ' dir="ltr"' : '';
    if (ltr && s.includes('@')) return `<td class="em"${ltr}>${e(s)}</td>`;
    if (ltr) return `<td class="ph"${ltr}>${e(s)}</td>`;
    return `<td${short[c] || ltr ? ' class="nw"' : ' class="tx"'}${ltr}>${e(s)}</td>`;
  };
  const foot = amountC >= 0 && kind[amountC] === 'num'
    ? `<tfoot><tr>${H.map((_, c) => c === amountC ? `<td class="nw n">${e(cards[0].v)}</td>` : c === 0 ? `<td>${e(t('الإجمالي'))}</td>` : '<td></td>').join('')}</tr></tfoot>`
    : '';

  const today = new Date().toLocaleDateString(dateLoc, { year: 'numeric', month: 'long', day: 'numeric' });
  const brand = companyBrand.company_name;
  const html = `<!doctype html><html lang="${isEn ? 'en' : 'ar'}" dir="${isEn ? 'ltr' : 'rtl'}"><head><meta charset="utf-8"><title>${e(title)} — ${e(brand)}</title><style>
    :root { --ink:#0F172A; --navy:#0B1B3A; --acc:#D4AF37; --line:#E2E8F0; --soft:#F8FAFC; --mu:#64748B;
            --good:#059669; --goodb:#ECFDF5; --wait:#B45309; --waitb:#FFFBEB; --bad:#B91C1C; --badb:#FEF2F2; }
    @page { size: A4 portrait; margin: 10mm 8mm 12mm;
            @bottom-center { content: "${e(t('صفحة'))} " counter(page) " ${e(t('من'))} " counter(pages); font: 9px 'Segoe UI', Tahoma, sans-serif; color: #94A3B8; } }
    * { box-sizing: border-box; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
    body { font-family: 'Segoe UI', Tahoma, Arial, sans-serif; color: var(--ink); font-size: 11.5px; margin: 0; }
    .h { background: linear-gradient(135deg, var(--navy), #13294F); color: #fff; padding: 16px 20px; border-radius: 12px;
         display: flex; justify-content: space-between; align-items: center; border-bottom: 3px solid var(--acc); }
    .h h1 { margin: 0; font-size: 24px; font-weight: 700; }
    .h .s { color: #CBD5E1; font-size: 13px; margin-top: 4px; }
    .h .b { font-weight: 800; letter-spacing: 2px; color: var(--acc); font-size: 13px; direction: ltr; }
    .cards { display: flex; flex-wrap: wrap; gap: 8px; margin: 12px 0 4px; }
    .card { flex: 1 1 150px; background: var(--soft); border: 1px solid var(--line); border-inline-start: 4px solid var(--acc);
            border-radius: 10px; padding: 8px 12px; }
    .card .k { color: var(--mu); font-size: 11.5px; } .card .v { font-size: 19px; font-weight: 700; margin-top: 2px; white-space: nowrap; }
    .card.good { border-inline-start-color: var(--good); } .card.good .v { color: var(--good); }
    .card.wait { border-inline-start-color: var(--wait); } .card.wait .v { color: var(--wait); }
    .bds { display: flex; flex-wrap: wrap; gap: 10px; margin: 10px 0; }
    .bd { flex: 1 1 220px; border: 1px solid var(--line); border-radius: 10px; padding: 8px 12px; break-inside: avoid; }
    .bd h3 { margin: 0 0 6px; font-size: 11px; color: var(--navy); }
    .bar { display: flex; align-items: center; gap: 6px; margin: 3px 0; }
    .bl { width: 90px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .bt { flex: 1; height: 7px; background: #EEF2F7; border-radius: 4px; overflow: hidden; }
    .bt i { display: block; height: 100%; background: var(--acc); border-radius: 4px; }
    .bar b { min-width: 28px; text-align: end; }
    h2 { font-size: 12px; color: var(--navy); margin: 14px 0 6px; }
    table { width: 100%; border-collapse: separate; border-spacing: 0; border: 1px solid var(--line); border-radius: 10px; overflow: hidden; }
    th { background: var(--navy); color: #fff; text-align: start; padding: 7px 8px; font-weight: 600; white-space: nowrap; }
    td { padding: 6px 8px; border-top: 1px solid var(--line); vertical-align: top; overflow-wrap: break-word; }
    tbody tr:nth-child(even) td { background: var(--soft); }
    tr { break-inside: avoid; } thead { display: table-header-group; } tfoot { display: table-row-group; }
    tfoot td { background: #EEF2F7; font-weight: 700; border-top: 2px solid var(--navy); }
    table { table-layout: fixed; } table.wide { font-size: 10px; } table.wide th, table.wide td { padding: 5px 4px; } th { white-space: normal !important; } td.em { word-break: break-all; } td.nw { white-space: normal; overflow-wrap: anywhere; } td.ph { white-space: nowrap; } .pill { white-space: nowrap; }
    .tx { min-width: 30mm; } .nw { white-space: nowrap; } .n { font-variant-numeric: tabular-nums; } .mu { color: #CBD5E1; }
    .pill { display: inline-block; padding: 1px 9px; border-radius: 999px; background: #EEF2F7; color: #334155; font-size: 10.5px; }
    .pill.good { background: var(--goodb); color: var(--good); } .pill.wait { background: var(--waitb); color: var(--wait); }
    .pill.bad { background: var(--badb); color: var(--bad); }
    .note { margin-top: 8px; color: var(--mu); font-size: 10px; }
    .f { margin-top: 12px; color: #94A3B8; font-size: 9px; text-align: center; letter-spacing: 1px; }
  </style></head><body>
    <div class="h"><div><h1>${e(title)}</h1><div class="s">${e(sub)} · ${e(today)} · ${fmtN(R.length)} ${e(t('سجل'))}</div></div><div class="b">${e(brand)}</div></div>
    ${cards.length ? `<div class="cards">${cards.map((c) => `<div class="card ${c.tone || ''}"><div class="k">${e(c.k)}</div><div class="v">${e(c.v)}</div></div>`).join('')}</div>` : ''}
    ${R.length > 30 && breakdowns.length ? `<div class="bds">${breakdowns.join('')}</div>` : ''}
    ${R.length > 30 ? `<h2>${e(t('التفاصيل'))}</h2>` : ''}
    <table${H.length > 7 ? ' class="wide"' : ''}>${cols}<thead><tr>${H.map((h) => `<th>${e(h)}</th>`).join('')}</tr></thead>
    <tbody>${shown.map((r) => `<tr>${r.map(cell).join('')}</tr>`).join('')}</tbody>${foot}</table>
    ${R.length > ROW_CAP ? `<div class="note">${e(t('ظاهر أول {0} من {1} — الكل في ملف CSV', ROW_CAP, fmtN(R.length)))}</div>` : ''}
    <div class="f">${e(brand)} CRM</div></body></html>`;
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
