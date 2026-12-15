import {companyBrand} from '../companyBrand';
import { Link } from 'react-router';
import { t } from '../i18n';
import { useState } from 'react';
import { Button, Card, Col, DatePicker, Form, Input, InputNumber, Modal, Popconfirm, Row, Select, Space, Table, Tabs, Tag } from 'antd';
import { DeleteOutlined, EditOutlined, PlusOutlined } from '@ant-design/icons';
import dayjs from 'dayjs';
import { api } from '../api';
import { d, Err, Kpis, money, PageTitle, useAction, useApi } from '../hooks';
import { EXPENSE_CAT, opts, PAY_METHOD, PAY_STATUS, REVENUE_CAT } from '../labels';

/** لوحة الحسابات: الأرقام + المصروفات + الإيرادات (modules/accounting.py). */
export function AccountsPage() {
  const ov = useApi<any>(companyBrand.construction?'/api/accounts/ledger-overview':'/api/accounts/overview');
  const k = ov.data?.kpis || {};
  return (
    <>
      <PageTitle title={t('الحسابات')} sub={companyBrand.construction?t("التحصيل والدفع الفعلي لكل الحسابات"):t('الإيرادات والمصروفات وصافي الربح')} />
      <Err error={ov.error} />
      {companyBrand.construction?<Kpis loading={ov.loading} items={[
        [t("المقبوضات"),money(k.revenue_paid)],[t("المدفوعات"),money(k.expense_paid)],
        [t("صافي التدفق النقدي"),money(Number(k.revenue_paid)-Number(k.expense_paid))],
      ]}/>:<><Kpis loading={ov.loading} items={[
        [t('الإيرادات'), money(k.revenue)], [t('المصروفات'), money(k.expenses)],
        [t('صافي الربح'), money(k.net_profit)], [t('متأخر التحصيل'), money(k.outstanding)],
      ]} />
      <Card style={{ marginBottom: 16 }} title={t('شهر بشهر')}>
        <Table size="small" rowKey="month" pagination={false} dataSource={ov.data?.monthly || []}
          columns={[
            { title: t('الشهر'), dataIndex: 'month' },
            { title: t('الإيرادات'), dataIndex: 'revenue', render: money },
            { title: t('المحصّل'), dataIndex: 'collected', render: money },
            { title: t('المصروفات'), dataIndex: 'expenses', render: money },
          ]} />
      </Card></>}
      <Card>
        <Tabs items={[
          { key: 'e', label: t('المصروفات'), children: <Ledger kind="expenses" onChange={ov.reload} /> },
          { key: 'r', label: t('الإيرادات'), children: <Ledger kind="revenues" onChange={ov.reload} /> },
          { key: 'l', label: t('التحليل'), children: <LedgerOverview /> },
        ]} />
      </Card>
    </>
  );
}

function Ledger({ kind, onChange }: { kind: 'expenses' | 'revenues'; onChange: () => void }) {
  const isExp = kind === 'expenses';
  const CAT = isExp ? EXPENSE_CAT : REVENUE_CAT;
  const dateKey = isExp ? 'expense_date' : 'entry_date';
  const [f, setF] = useState<{ category?: string; payment_method?: string; from?: string; to?: string }>({});
  // السيرفر بيفلتر بالفئة بس — طريقة الدفع والتواريخ بتتفلتر هنا
  const { data, error, loading, reload } = useApi<any>(`/api/${kind}` + (f.category ? `?category=${f.category}` : ''));
  const { run } = useAction();
  const [edit, setEdit] = useState<any | null>(null);
  const rows: any[] = (data?.[kind] || []).filter((r: any) =>
    (!f.payment_method || r.payment_method === f.payment_method)
    && (!f.from || String(r[dateKey] || '') >= f.from) && (!f.to || String(r[dateKey] || '') <= f.to));
  const sum = (st?: string) => rows.filter((r) => !st || r.status === st).reduce((a, r) => a + Number(r.amount || 0), 0);
  const done = () => { reload(); onChange(); };

  return (
    <>
      <Err error={error} />
      <Space wrap style={{ marginBottom: 12 }}>
        <Button type="primary" icon={<PlusOutlined />} onClick={() => setEdit({})}>{isExp ? t('مصروف جديد') : t('إيراد جديد')}</Button>
        <Select allowClear placeholder={t('كل الفئات')} style={{ width: 160 }} options={opts(CAT)} onChange={(category) => setF({ ...f, category })} />
        <Select allowClear placeholder={t('كل طرق الدفع')} style={{ width: 150 }} options={opts(PAY_METHOD)} onChange={(payment_method) => setF({ ...f, payment_method })} />
        <DatePicker.RangePicker placeholder={[t('من تاريخ'), t('لحد تاريخ')]} onChange={(r) => setF({ ...f, from: r?.[0]?.format('YYYY-MM-DD'), to: r?.[1]?.format('YYYY-MM-DD') })} />
      </Space>
      <Kpis items={[[t('الإجمالي'), money(sum())], [t('المدفوع'), money(sum('paid'))], [t('المعلّق'), money(sum('pending'))], [t('العدد'), rows.length]]} loading={loading} />
      <Table rowKey="id" loading={loading} dataSource={rows} scroll={{ x: 800 }}
        columns={[
          { title: t('التاريخ'), dataIndex: dateKey, render: d },
          { title: t('البيان'), dataIndex: 'label', render: (v, r: any) => <>{v || '—'}{r.note && <div style={{ fontSize: 12, opacity: 0.6 }}>{r.note}</div>}</> },
          { title: t('الفئة'), dataIndex: 'category', render: (v) => CAT[v] || v },
          { title: t('المبلغ'), dataIndex: 'amount', render: money },
          { title: t('طريقة الدفع'), dataIndex: 'payment_method', render: (v) => PAY_METHOD[v] || v || '—' },
          { title: t('الحالة'), dataIndex: 'status', render: (v) => <Tag color={PAY_STATUS[v]?.color}>{PAY_STATUS[v]?.label || v}</Tag> },
          {
            title: '', width: 110, render: (_, r: any) => r.construction_record_id
              ? <Link to={'/construction?site='+r.construction_site_id}>{t('إدارة الإنشاءات')}</Link>
              : <Space>
              <Button size="small" type="text" icon={<EditOutlined />} onClick={() => setEdit(r)} />
              <Popconfirm title={t('نمسحه؟')} okText={t('مسح')} cancelText={t('لأ')}
                onConfirm={() => run(() => api(`/api/${kind}/${r.id}`, { method: 'DELETE' }), t('اتمسح'), done)}>
                <Button size="small" type="text" danger icon={<DeleteOutlined />} />
              </Popconfirm>
            </Space>,
          },
        ]} />
      <EntryForm kind={kind} value={edit} onClose={() => setEdit(null)} onDone={done} />
    </>
  );
}

function EntryForm({ kind, value, onClose, onDone }: { kind: 'expenses' | 'revenues'; value: any | null; onClose: () => void; onDone: () => void }) {
  const isExp = kind === 'expenses';
  const dateKey = isExp ? 'expense_date' : 'entry_date';
  const [form] = Form.useForm();
  const { run, busy } = useAction();
  const isEdit = !!value?.id;
  // فئات «من صفقة» بتتعمل لوحدها من شاشة الصفقات — مش إدخال يدوي
  const cats = isExp ? opts(EXPENSE_CAT) : opts(REVENUE_CAT);
  return (
    <Modal title={isEdit ? t('تعديل') : isExp ? t('مصروف جديد') : t('إيراد جديد')} open={!!value} onCancel={onClose}
      okText={t('حفظ')} cancelText={t('إلغاء')} confirmLoading={busy} destroyOnHidden
      afterOpenChange={(o) => o && form.setFieldsValue({
        category: isExp ? 'misc' : 'other', status: 'paid', currency: 'AED', ...value,
        [dateKey]: value?.[dateKey] ? dayjs(value[dateKey]) : dayjs(),
      })}
      onOk={() => form.validateFields().then((v) => run(
        () => api(isEdit ? `/api/${kind}/${value.id}` : `/api/${kind}`, {
          method: isEdit ? 'PATCH' : 'POST',
          body: { ...v, [dateKey]: v[dateKey] ? dayjs(v[dateKey]).format('YYYY-MM-DD') : null },
        }), t('اتحفظ ✅'), () => { onDone(); onClose(); }))}>
      <Form form={form} layout="vertical">
        <Form.Item name="label" label={t('البيان')} rules={[{ required: true, message: t('اكتب البيان') }]}><Input /></Form.Item>
        <Row gutter={12}>
          <Col span={12}><Form.Item name="amount" label={t('المبلغ (د.إ)')} rules={[{ required: true, message: t('المبلغ مطلوب') }]}><InputNumber min={0} style={{ width: '100%' }} /></Form.Item></Col>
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
        [t('الإيرادات'), money(k.revenue_total)], [t('تغيير الإيرادات'), pct(k.revenue_mom)],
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
