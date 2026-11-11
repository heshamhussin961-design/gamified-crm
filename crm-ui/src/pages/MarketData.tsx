import { useEffect, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router';
import { Alert, Button, Card, Col, DatePicker, Descriptions, Drawer, Empty, Input, InputNumber, Row, Select, Space, Statistic, Table, Tag, Typography } from 'antd';
import dayjs from 'dayjs';
import { isEn, t } from '../i18n';
import { Err, PageTitle, useApi, money, downloadCsv } from '../hooks';
import { api } from '../api';

const values: Record<string, string> = {
  'Dubai': t('دبي'), 'Abu Dhabi': t('أبوظبي'), 'ready': t('جاهز'), 'off-plan': t('على المخطط'),
  'primary': t('بيع أول'), 'secondary': t('إعادة بيع'), 'court-mandated': t('بحكم قضائي'),
  'apartment': t('شقة'), 'villa': t('فيلا'), 'townhouse / attached villa': t('تاون هاوس / فيلا متصلة'),
  'plot for villa': t('أرض فيلا'), 'farm': t('مزرعة'), 'office': t('مكتب'), 'retail': t('محل تجاري'),
  'duplex': t('دوبلكس'), 'penthouse': t('بنتهاوس'), 'other': t('أخرى'), 'residential': t('سكني'),
  'commercial': t('تجاري'), 'agricultural': t('زراعي'), 'unclassified': t('غير مصنف'), 'studio': t('استوديو'),
};
const sourceTypesArabic: Record<string, string> = {
  'plot': t('أرض'), 'townhouse': t('تاون هاوس'), 'shop': t('محل تجاري'),
  'clinic / hospital': t('عيادة / مستشفى'), 'cooling utility': t('مرفق تبريد'), 'factory': t('مصنع'),
  'hotel / resort / serviced apartments': t('فندق / منتجع / شقق فندقية'), 'mall / market / retail center': t('مركز تجاري / سوق'),
  'mosque': t('مسجد'), 'office complex': t('مجمع مكاتب'), 'petrol station': t('محطة وقود'), 'park': t('حديقة'),
  'parking': t('مواقف سيارات'), 'residential complex': t('مجمع سكني'), 'residential complex (staff accommodation)': t('مجمع سكني للموظفين'),
  'school': t('مدرسة'), 'workshop': t('ورشة'), 'other commercial plot': t('أرض تجارية أخرى'), 'other industrial plot': t('أرض صناعية أخرى'),
  'other mixed-use plot': t('أرض متعددة الاستخدامات أخرى'), 'other plot': t('أرض أخرى'), 'other public plot': t('أرض مرافق عامة أخرى'),
  'other recreational plot': t('أرض ترفيهية أخرى'), 'other residential plot': t('أرض سكنية أخرى'), 'other temporary plot': t('أرض استخدام مؤقت أخرى'),
};
const label = (v: string): string => {
  if (!isEn && sourceTypesArabic[v]) return sourceTypesArabic[v];
  if (!isEn && v?.startsWith('plot for ')) return t('أرض مخصصة لـ{0}', label(v.slice(9)));
  if (!isEn && /^\d+ beds?$/.test(v || '')) return t('{0} غرف نوم', v.split(' ')[0]);
  return values[v] || v || '—';
};
const sourceName = (v: string) => v === 'dari' ? 'DARI / ADREC' : 'DXBinteract';
const captured = (v: string) => v ? new Date(v).toLocaleString(isEn ? 'en-AE' : 'ar-AE', { timeZone: 'Asia/Dubai' }) : '—';
const numeric = (v: unknown) => v == null ? '—' : Number(v).toLocaleString(isEn ? 'en-AE' : 'ar-AE', { maximumFractionDigits: 2 });
const csvCell = (v: unknown) => typeof v === 'string' && /^[\s]*[=+@-]/.test(v) ? "'" + v : v;

function useSales(path: string) {
  const [revision, setRevision] = useState(0);
  const [state, setState] = useState<{ path: string; data: any; loading: boolean; error: string }>({ path, data: null, loading: true, error: '' });
  useEffect(() => {
    let active = true;
    setState({ path, data: null, loading: true, error: '' });
    api(path).then(data => { if (active) setState({ path, data, loading: false, error: '' }); }, e => { if (active) setState({ path, data: null, loading: false, error: e.message }); });
    return () => { active = false; };
  }, [path, revision]);
  return { ...(state.path === path ? state : { data: null, loading: true, error: '' }), reload: () => setRevision(v => v + 1) };
}

export function MarketDataPage() {
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const [detail, setDetail] = useState<any>(null);
  const source = useApi<any>('/api/market-data/status');
  const options = useApi<any>('/api/market-data/choices');
  const query = new URLSearchParams(params); query.set('limit', '25');
  const result = useSales('/api/market-data/sales?' + query.toString());
  const update = (key: string, value: unknown) => { const next = new URLSearchParams(params); next.delete('offset'); value == null || value === '' ? next.delete(key) : next.set(key, String(value)); setParams(next); };
  const totals = result.data?.totals;
  const rows = result.data?.rows || [];
  const reload = () => { source.reload(); options.reload(); result.reload(); };
  const filters: [string, string][] = [['emirate', t('الإمارة')], ['project', t('المشروع')], ['district', t('المنطقة')], ['property_type', t('نوع العقار')], ['sale_type', t('حالة البيع')], ['sequence', t('نوع الصفقة')]];
  return <>
    <PageTitle title={t('السوق وحركات البيع')} sub={t('بيانات DXBinteract وداري المحفوظة داخل الشركة')} extra={<Button onClick={reload}>{t('تحديث العرض')}</Button>} />
    <Err error={source.error || result.error || options.error} />
    {source.data?.refresh?.enabled && <Alert type="info" showIcon style={{ marginBottom: 16 }} message={t('سلمى — تحديث يومي الساعة ٩ صباحًا بتوقيت دبي')} description={t('التحديث يجمع بيانات جديدة من كروم على جهازك. يلزم أن يكون الكمبيوتر وكروم متاحين والحساب مفتوحًا. وقت الحفظ والتغطية ظاهران لكل مصدر أدناه.')} />}
    {source.data?.last_refresh && <Typography.Paragraph>{t('آخر محاولة تحديث')}: {captured(source.data.last_refresh.finished_at || source.data.last_refresh.started_at)} — {source.data.last_refresh.status === 'completed' ? t('اكتمل تحديث البيانات') : source.data.last_refresh.status === 'running' ? t('التحديث جارٍ') : t('تعذر التحديث؛ البيانات السابقة محفوظة')}</Typography.Paragraph>}
    <Alert type="info" showIcon style={{ marginBottom: 16 }} message={t('أرقام السوق تخص السجلات المحفوظة والفلاتر المختارة')} description={t('هذه بيانات سوق من المصادر، وليست صفقات أو إيرادات الصائب. تاريخ الحفظ لا يعني أن الأسعار أو الوحدات متاحة الآن. تحديث العرض يقرأ آخر نسخة محفوظة ولا يجمع بيانات جديدة من المصدر.')} />
    <Row gutter={[16, 16]} style={{ marginBottom: 16 }}>{(source.data?.sources || []).map((s: any) => <Col xs={24} lg={12} key={s.key}>
      <Card title={s.name} extra={<a href={s.url} target="_blank" rel="noopener noreferrer">{t('فتح المصدر')}</a>}>
        {s.snapshot ? <>
          <Tag color={s.snapshot.coverage === 'full_export' ? 'green' : 'gold'}>{s.snapshot.coverage === 'full_export' ? t('تصدير المصدر كامل لهذه النسخة') : t('عينة من النتائج الظاهرة بالمصدر')}</Tag>
          <Statistic title={t('حركات محفوظة')} value={s.stored_rows ?? s.snapshot.record_count} />
          <div>{t('حركات آخر نسخة محفوظة')}: {numeric(s.snapshot.record_count)}</div>
          {s.snapshot.source_total != null && <div>{t('عدد النتائج في المصدر لهذه الفترة')}: {numeric(s.snapshot.source_total)}</div>}
          <Typography.Paragraph style={{ marginTop: 8, marginBottom: 0 }}>{t('آخر حفظ بتوقيت دبي')}: {captured(s.snapshot.captured_at)}</Typography.Paragraph>
          <div>{t('فترة الحركات')}: <bdi>{s.snapshot.summary?.date_from} — {s.snapshot.summary?.date_to}</bdi></div>
          {s.snapshot.coverage !== 'full_export' && <Typography.Text type="warning">{t('التغطية جزئية؛ لا تمثل كل معاملات دبي أو إجمالي السوق.')}</Typography.Text>}
          <div style={{ marginTop: 8 }}><Button onClick={() => update('source', s.key)}>{t('عرض حركات المصدر')}</Button></div>
        </> : <Empty description={t('لم يتم حفظ بيانات من هذا المصدر بعد')} />}
      </Card>
    </Col>)}</Row>
    <Card style={{ marginBottom: 16 }}>
      <Row gutter={[12, 12]}>
        <Col xs={24} md={12}><Input.Search allowClear aria-label={t('بحث في المشروع والمنطقة')} placeholder={t('بحث في المشروع والمنطقة')} defaultValue={params.get('q') || ''} onSearch={q => update('q', q)} /></Col>
        <Col xs={24} md={12}><Select aria-label={t('المصدر')} placeholder={t('كل المصادر')} allowClear style={{ width: '100%' }} value={params.get('source') || undefined} onChange={v => update('source', v)} options={[{ value: 'dari', label: 'DARI / ADREC' }, { value: 'dxbinteract', label: 'DXBinteract' }]} /></Col>
        {filters.map(([key, title]) => <Col xs={24} md={8} xl={4} key={key}><Select showSearch allowClear aria-label={title} placeholder={title} style={{ width: '100%' }} value={params.get(key) || undefined} optionFilterProp="label" onChange={v => update(key, v)} options={(options.data?.[key] || []).map((v: string) => ({ value: v, label: label(v) }))} /></Col>)}
        <Col xs={24} md={12}><Space wrap><span>{t('تاريخ البيع من')}</span><DatePicker aria-label={t('تاريخ البيع من')} value={params.get('date_from') ? dayjs(params.get('date_from')) : null} onChange={d => update('date_from', d?.format('YYYY-MM-DD'))} /><span>{t('إلى')}</span><DatePicker aria-label={t('تاريخ البيع إلى')} value={params.get('date_to') ? dayjs(params.get('date_to')) : null} onChange={d => update('date_to', d?.format('YYYY-MM-DD'))} /></Space></Col>
        <Col xs={24} md={12}><Space wrap><InputNumber min={0} aria-label={t('أقل سعر بالدرهم')} placeholder={t('أقل سعر بالدرهم')} value={params.has('min_price') ? Number(params.get('min_price')) : null} onChange={v => update('min_price', v)} /><InputNumber min={0} aria-label={t('أعلى سعر بالدرهم')} placeholder={t('أعلى سعر بالدرهم')} value={params.has('max_price') ? Number(params.get('max_price')) : null} onChange={v => update('max_price', v)} /><Select aria-label={t('ترتيب تاريخ البيع')} value={params.get('sort') || 'desc'} onChange={v => update('sort', v)} options={[{ value: 'desc', label: t('الأحدث أولًا') }, { value: 'asc', label: t('الأقدم أولًا') }]} /><Button onClick={() => setParams({})}>{t('مسح الفلاتر')}</Button></Space></Col>
      </Row>
    </Card>
    <Row gutter={[12, 12]} style={{ marginBottom: 16 }}>
      <Col xs={12} lg={6}><Card><Statistic title={t('عدد النتائج المحفوظة')} value={totals?.total ?? '—'} /></Card></Col>
      <Col xs={12} lg={6}><Card><Statistic title={t('قيمة النتائج بالدرهم')} value={totals?.value_aed == null ? '—' : numeric(totals.value_aed)} /></Card></Col>
      <Col xs={12} lg={6}><Card><Statistic title={t('متوسط قيمة الصفقة بالدرهم')} value={totals?.average_aed == null ? '—' : numeric(totals.average_aed)} /></Card></Col>
      <Col xs={12} lg={6}><Card><Statistic title={t('مشاريع في النتائج')} value={totals?.projects ?? '—'} /></Card></Col>
    </Row>
    <Card title={t('حركات البيع المسجلة')} extra={<Button disabled={!rows.length} onClick={() => downloadCsv('market-sales-page', ['Source', 'Date', 'Emirate', 'Project', 'District', 'Property type', 'Sale type', 'Price AED', 'Area sqm', 'Captured at'], rows.map((r: any) => [sourceName(r.source), r.sale_date, r.emirate, r.project, r.district, r.property_type, r.sale_type, r.price_aed, r.area_sqm, r.captured_at].map(csvCell)))}>{t('تنزيل الصفحة الحالية CSV')}</Button>}>
      <Table<any> rowKey={r => r.snapshot_id + ':' + r.row_no} loading={result.loading} dataSource={rows} scroll={{ x: 1050 }} pagination={{ current: Math.floor(Number(params.get('offset') || 0) / 25) + 1, pageSize: 25, total: totals?.total || 0, showSizeChanger: false, onChange: page => { const next = new URLSearchParams(params); next.set('offset', String((page - 1) * 25)); setParams(next); } }} columns={[
        { title: t('تاريخ البيع'), dataIndex: 'sale_date' }, { title: t('المصدر'), dataIndex: 'source', render: sourceName },
        { title: t('المشروع'), dataIndex: 'project', render: (v, r) => <Button type="link" style={{ whiteSpace: 'normal', height: 'auto', textAlign: 'start' }} onClick={() => setDetail(r)}>{v || t('التفاصيل')}</Button> },
        { title: t('المنطقة'), dataIndex: 'district' }, { title: t('نوع العقار'), dataIndex: 'property_type', render: label },
        { title: t('حالة البيع'), dataIndex: 'sale_type', render: label }, { title: t('نوع الصفقة'), dataIndex: 'sequence', render: label },
        { title: t('السعر'), dataIndex: 'price_aed', render: money }, { title: t('المساحة م²'), dataIndex: 'area_sqm', render: numeric },
      ]} />
    </Card>
    <Card title={t('حركة النتائج شهريًا — آخر ٣٦ شهرًا متاحًا')} style={{ marginTop: 16 }}>
      <Table size="small" rowKey="month" dataSource={result.data?.trend || []} pagination={{ pageSize: 12 }} columns={[{ title: t('الشهر'), dataIndex: 'month' }, { title: t('عدد الحركات'), dataIndex: 'volume' }, { title: t('القيمة بالدرهم'), dataIndex: 'value_aed', render: money }]} />
    </Card>
    <Drawer width={640} open={!!detail} onClose={() => setDetail(null)} title={t('تفاصيل حركة البيع')}>
      {detail && <><Descriptions column={1} bordered items={[
        { key: 'source', label: t('المصدر'), children: <a href={detail.source_url} target="_blank" rel="noopener noreferrer">{sourceName(detail.source)}</a> },
        ...[['sale_date', t('تاريخ البيع')], ['project', t('المشروع')], ['district', t('المنطقة')], ['community', t('المجمع')], ['property_type', t('نوع العقار')], ['layout', t('التوزيع')], ['sale_type', t('حالة البيع')], ['sequence', t('نوع الصفقة')]].map(([key, title]) => ({ key, label: title, children: label(detail[key]) })),
        { key: 'price', label: t('السعر'), children: money(detail.price_aed) }, { key: 'area', label: t('المساحة المباعة م²'), children: numeric(detail.area_sqm) },
        { key: 'plot', label: t('مساحة الأرض م²'), children: numeric(detail.plot_sqm) }, { key: 'rate', label: t('درهم لكل متر مربع'), children: numeric(detail.rate_sqm) },
        { key: 'share', label: t('الحصة المباعة'), children: detail.share == null ? '—' : numeric(Number(detail.share) * 100) + '%' },
        { key: 'saved', label: t('آخر حفظ بتوقيت دبي'), children: captured(detail.captured_at) },
      ]} /><Alert style={{ marginTop: 16 }} type="info" message={t('البحث في الكتالوج بالاسم لا يثبت تطابق المشروع؛ راجع المطور والموقع.')} />
      <Button style={{ marginTop: 16 }} disabled={!detail.project} onClick={() => navigate('/offplan?q=' + encodeURIComponent(detail.project))}>{t('ابحث عن المشروع في كتالوج الشركة')}</Button>
      {detail.source === 'dxbinteract' && <Typography.Paragraph style={{ marginTop: 16 }}>{t('مساحات دبي محولة من القدم المربع كما يعرضها المصدر؛ قد تكون مقربة أو تقديرية.')}</Typography.Paragraph>}
      {detail.original?.visible_cells && <Typography.Paragraph style={{ whiteSpace: 'pre-wrap', marginTop: 16 }} dir="ltr">{detail.original.visible_cells.join('\n\n')}</Typography.Paragraph>}
      </>}
    </Drawer>
  </>;
}
