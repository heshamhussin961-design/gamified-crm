import { t } from '../i18n';
import { useEffect, useState } from 'react';
import { allRevenues } from '../verifiedPages';
import { Button, Card, Col, DatePicker, Form, Input, InputNumber, Modal, Popconfirm, Row, Select, Space, Table, Tabs, Tag } from 'antd';
import { DeleteOutlined, EditOutlined, PlusOutlined } from '@ant-design/icons';
import dayjs from 'dayjs';
import { api } from '../api';
import { d, Err, Kpis, money, PageTitle, useAction, useApi } from '../hooks';
import { EXPENSE_CAT, opts, PAY_METHOD, PAY_STATUS, REVENUE_CAT } from '../labels';

/** لوحة الحسابات: الأرقام + المصروفات + الإيرادات (modules/accounting.py). */
export function AccountsPage() {
  const ov = useApi<any>('/api/accounts/overview');
  const [revision, setRevision] = useState(0);
  const changed = () => { setRevision(n => n + 1); ov.reload(); };
  const k = ov.data?.kpis || {};
  const writable = !ov.error && ov.data?.can_edit_ledger === true;
  return (
    <>
      <PageTitle title={t('الحسابات')} sub={t('الإيرادات والمصروفات وصافي الربح')} />
      <Err error={ov.error} />
      <Kpis loading={ov.loading} items={[
        [t('الإيرادات'), money(k.revenue_total ?? k.revenue)], [t('المحصّل'), money(k.revenue_paid ?? k.collected)],
        [t('المصروفات'), money(k.expenses)], [t('صافي الربح'), money(k.net_profit)],
        [t('المتبقي من العمولة'), money(k.outstanding)], [t('متأخر التحصيل'), money(k.overdue_amount)],
      ]} />
      <Card style={{ marginBottom: 16 }} title={t('شهر بشهر')}>
        <Table size="small" rowKey="month" pagination={false} dataSource={ov.data?.monthly || []}
          columns={[
            { title: t('الشهر'), dataIndex: 'month' },
            { title: t('الإيرادات'), dataIndex: 'revenue_total', render: money },
            { title: t('المحصّل'), dataIndex: 'paid_revenue', render: money },
            { title: t('المصروفات'), dataIndex: 'expenses', render: money },
          ]} />
      </Card>
      <Card>
        {ov.data && !ov.error && <Tabs key={String(writable)} items={[
          ...(writable && ov.data.can_view_expenses !== false ? [{ key: 'e', label: t('المصروفات'), children: <Ledger kind="expenses" writable={writable} onChange={changed} /> }] : []),
          { key: 'r', label: t('الإيرادات'), children: <Ledger kind="revenues" writable={writable} onChange={changed} /> },
          { key: 'l', label: t('التحليل'), children: <LedgerOverview key={revision} /> },
        ]} />}
      </Card>
    </>
  );
}

function Ledger({ kind, writable, onChange }: { writable: boolean; kind: 'expenses' | 'revenues'; onChange: () => void }) {
  const isExp = kind === 'expenses';
  const CAT = isExp ? EXPENSE_CAT : REVENUE_CAT;
  const dateKey = isExp ? 'expense_date' : 'entry_date';
  const [f, setF] = useState<{ category?: string; payment_method?: string; from?: string; to?: string }>({});
  // السيرفر بيفلتر بالفئة بس — طريقة الدفع والتواريخ بتتفلتر هنا
  const path = '/api/' + kind + (f.category ? '?category=' + encodeURIComponent(f.category) : '');
  const expenses = useApi<any>(isExp ? path : null);
  const [attempt, setAttempt] = useState(0);
  const [result, setResult] = useState<{ path: string; attempt: number; rows: any[]; failed: boolean }>();
  useEffect(() => {
    if (isExp) return;
    let active = true;
    api(path).then(first => allRevenues(path, first, api, () => active)).then(
      rows => { if (active) setResult({ path, attempt, rows, failed: false }); },
      () => { if (active) setResult({ path, attempt, rows: [], failed: true }); },
    );
    return () => { active = false; };
  }, [path, attempt, isExp]);
  const complete = result?.path === path && result.attempt === attempt ? result : undefined;
  const loading = isExp ? expenses.loading : !complete;
  const error = isExp ? expenses.error : complete?.failed ? t('تعذر تحميل النتائج') : '';
  const data = isExp ? expenses.data : { revenues: complete?.rows };
  const reload = isExp ? expenses.reload : () => setAttempt(n => n + 1);
  const { run } = useAction();
  const [edit, setEdit] = useState<any | null>(null);
  const rows: any[] = (data?.[kind] || []).filter((r: any) =>
    (!f.payment_method || r.payment_method === f.payment_method)
    && (!f.from || String(r[dateKey] || '') >= f.from) && (!f.to || String(r[dateKey] || '') <= f.to));
  const active = rows.filter(r => r.status !== 'cancelled');
  const sum = (paid = false) => active.reduce((total, r) => {
    const amount = paid ? r.paid_amount ?? (r.status === 'pending' ? 0 : r.amount) : r.amount;
    return total + Math.round(Number(amount || 0) * 100);
  }, 0);
  const total = sum(), paid = sum(true);
  const done = () => { reload(); onChange(); };

  return (
    <>
      <Err error={error} />
      {!isExp && error && <Button onClick={reload}>{t('إعادة المحاولة')}</Button>}
      <Space wrap style={{ marginBottom: 12 }}>
        {writable && <Button type="primary" icon={<PlusOutlined />} onClick={() => setEdit({})}>{isExp ? t('مصروف جديد') : t('إيراد جديد')}</Button>}
        <Select allowClear aria-label={t('كل الفئات')} placeholder={t('كل الفئات')} style={{ width: 160 }} options={opts(CAT)} onChange={(category) => setF({ ...f, category })} />
        <Select allowClear aria-label={t('كل طرق الدفع')} placeholder={t('كل طرق الدفع')} style={{ width: 150 }} options={opts(PAY_METHOD)} onChange={(payment_method) => setF({ ...f, payment_method })} />
        <DatePicker.RangePicker placeholder={[t('من تاريخ'), t('لحد تاريخ')]} onChange={(r) => setF({ ...f, from: r?.[0]?.format('YYYY-MM-DD'), to: r?.[1]?.format('YYYY-MM-DD') })} />
      </Space>
      {!error && <Kpis items={[[t('الإجمالي'), money(total / 100)], [t('المدفوع'), money(paid / 100)], [t('المعلّق'), money((total - paid) / 100)], [t('العدد'), active.length]]} loading={loading} />}
      <Table rowKey="id" loading={loading} dataSource={rows} scroll={{ x: 800 }}
        columns={[
          { title: t('التاريخ'), dataIndex: dateKey, render: d },
          { title: t('البيان'), dataIndex: 'label', render: (v, r: any) => <>{v || '—'}{r.note && <div style={{ fontSize: 12, opacity: 0.6 }}>{r.note}</div>}</> },
          { title: t('الفئة'), dataIndex: 'category', render: (v) => CAT[v] || v },
          { title: t('المبلغ'), dataIndex: 'amount', render: money },
          { title: t('طريقة الدفع'), dataIndex: 'payment_method', render: (v) => PAY_METHOD[v] || v || '—' },
          { title: t('الحالة'), dataIndex: 'status', render: (v, r: any) => v === 'pending' && Number(r.paid_amount) > 0
            ? <Tag color="gold">{t('المدفوع {0} من {1}', money(r.paid_amount), money(r.amount))}</Tag>
            : <Tag color={PAY_STATUS[v]?.color}>{PAY_STATUS[v]?.label || v}</Tag> },
          ...(writable ? [{
            title: '', width: 130, render: (_: unknown, r: any) => r.transaction_id || r.reversed_transaction_id ? <Tag>{t('قيد مرتبط بصفقة')}</Tag> : <Space>
              <Button size="small" type="text" aria-label={[t('تعديل'), r.label || (isExp ? t('المصروفات') : t('الإيرادات'))].join(' ')} icon={<EditOutlined />} onClick={() => setEdit(r)} />
              <Popconfirm title={t('نمسحه؟')} okText={t('مسح')} cancelText={t('لأ')}
                onConfirm={() => run(() => api(`/api/${kind}/${r.id}`, { method: 'DELETE' }), t('اتمسح'), done)}>
                <Button size="small" type="text" danger aria-label={[t('مسح'), r.label || (isExp ? t('المصروفات') : t('الإيرادات'))].join(' ')} icon={<DeleteOutlined />} />
              </Popconfirm>
            </Space>,
          }] : []),
        ]} />
      {writable && edit && <EntryForm kind={kind} value={edit} onClose={() => setEdit(null)} onDone={done} />}
    </>
  );
}

function EntryForm({ kind, value, onClose, onDone }: { kind: 'expenses' | 'revenues'; value: any | null; onClose: () => void; onDone: () => void }) {
  const [requestKey] = useState(() => crypto.randomUUID());
  const isExp = kind === 'expenses';
  const dateKey = isExp ? 'expense_date' : 'entry_date';
  const [form] = Form.useForm();
  const { run, busy } = useAction();
  const isEdit = !!value?.id;
  // المحاسب يقدر يسجل عمولة يدوية لصفقة خارج النظام.
  const cats = isExp ? opts(EXPENSE_CAT) : opts(REVENUE_CAT);
  return (
    <Modal title={isEdit ? t('تعديل') : isExp ? t('مصروف جديد') : t('إيراد جديد')} open={!!value} onCancel={onClose}
      okText={t('حفظ')} cancelText={t('إلغاء')} confirmLoading={busy} destroyOnHidden
      onOk={() => form.submit()}>
      {/* Initialize on mount. A late animation callback must never overwrite typing. */}
      <Form form={form} layout="vertical" preserve={false} clearOnDestroy
        initialValues={{
          category: isExp ? 'misc' : 'other', status: 'paid', currency: 'AED', ...value,
          [dateKey]: value?.[dateKey] ? dayjs(value[dateKey]) : dayjs(),
        }} onFinish={(v) => run(
        () => api(isEdit ? `/api/${kind}/${value.id}` : `/api/${kind}`, {
          method: isEdit ? 'PATCH' : 'POST',
          body: { ...v, request_key: isEdit ? undefined : requestKey, [dateKey]: v[dateKey] ? dayjs(v[dateKey]).format('YYYY-MM-DD') : null },
        }), t('اتحفظ ✅'), () => { onDone(); onClose(); })}>
        <Form.Item name="label" label={t('البيان')} rules={[{ required: true, message: t('اكتب البيان') }]}><Input /></Form.Item>
        <Row gutter={12}>
          <Col span={12}><Form.Item name="amount" label={t('المبلغ (د.إ)')} rules={[{ required: true, message: t('المبلغ مطلوب') }]}><InputNumber min={0.01} precision={2} style={{ width: '100%' }} /></Form.Item></Col>
          <Col span={12}><Form.Item name={dateKey} label={t('التاريخ')}><DatePicker style={{ width: '100%' }} /></Form.Item></Col>
          <Col span={12}><Form.Item name="category" label={t('الفئة')}><Select options={cats} /></Form.Item></Col>
          <Col span={12}><Form.Item name="payment_method" label={t('طريقة الدفع')}><Select allowClear options={opts(PAY_METHOD)} /></Form.Item></Col>
          <Col span={12}><Form.Item name="status" label={t('الحالة')}><Select options={opts(PAY_STATUS)} /></Form.Item></Col>
        </Row>
        <Form.Item name="note" label={t('ملاحظات')}><Input.TextArea autoSize={{ minRows: 2 }} /></Form.Item>
      </Form>
    </Modal>
  );
}

/** التحليل: المصروفات والإيرادات حسب البند والفئة + التغيير عن الشهر اللي فات. */
function LedgerOverview() {
  const { data, error, loading } = useApi<any>('/api/accounts/ledger-overview');
  const k = data?.kpis || {};
  const pct = (v: any) => (v == null ? '—' : `${v > 0 ? '+' : ''}${Math.round(v)}%`);
  return (
    <>
      <Err error={error} />
      <Kpis loading={loading} items={[
        [t('المصروفات'), money(k.expense_total)], [t('تغيير المصروفات'), pct(k.expense_mom)],
        [t('الإيرادات'), money(k.revenue_total ?? k.revenue)], [t('تغيير الإيرادات'), pct(k.revenue_mom)],
      ]} />
      <Row gutter={16}>
        <Col xs={24} md={12}>
          <Card title={t('المصروفات حسب البند')} size="small">
            <Table size="small" rowKey="label" pagination={false} dataSource={data?.expense_by_label || []}
              columns={[{ title: t('البند'), dataIndex: 'label' }, { title: t('المبلغ'), dataIndex: 'amount', render: money }]} />
          </Card>
        </Col>
        <Col xs={24} md={12}>
          <Card title={t('الإيرادات حسب البند')} size="small">
            <Table size="small" rowKey="label" pagination={false} dataSource={data?.revenue_by_label || []}
              columns={[{ title: t('البند'), dataIndex: 'label' }, { title: t('المبلغ'), dataIndex: 'amount', render: money }]} />
          </Card>
        </Col>
      </Row>
    </>
  );
}
