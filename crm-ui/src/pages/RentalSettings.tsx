import { isEn, systemText, t } from '../i18n';
import { useState } from 'react';
import { Alert, Button, Card, DatePicker, Empty, Form, Input, InputNumber, Modal, Select, Space, Switch, Table, Tag, Typography } from 'antd';
import dayjs from 'dayjs';
import { api } from '../api';
import { Err, PageTitle, useAction, useApi } from '../hooks';

type Plan = { id: string; name: string; amount: string | null; currency: string; months: number; seats: number; active: boolean; version: number };
type Access = { mode: string; managed: boolean; active: boolean; suspended: boolean; reason: string; evaluation_until?: string; version: number | null };
type Settings = { plans: Plan[]; can_manage: boolean; gateway_ready: boolean; subscription: { ends_at: string; active: boolean } | null; access?: Access };

export function RentalSettingsPage() {
  const { data, error, loading, reload } = useApi<Settings>('/api/billing/rental');
  const { run, busy } = useAction();
  const [editing, setEditing] = useState<Plan | null | undefined>(undefined);
  const [form] = Form.useForm();
  const [accessForm] = Form.useForm();
  const [accessOpen, setAccessOpen] = useState(false);
  const edit = (plan: Plan | null) => {
    form.resetFields();
    form.setFieldsValue(plan ? { ...plan, amount: plan.amount === null ? null : Number(plan.amount) } : { currency: 'AED', months: 1, seats: 1, active: false, amount: null });
    setEditing(plan);
  };
  return <>
    <PageTitle title={t("أسعار واشتراكات النظام")} extra={<Space><Button onClick={reload}>{t("تحديث")}</Button>{data?.can_manage && <Button type="primary" onClick={() => edit(null)}>{t("إضافة خطة")}</Button>}</Space>} />
    <Err error={error} />
    <Alert type="info" showIcon style={{ marginBottom: 16 }} message={t("السعر بتحدده أنت لكل خطة")} description={t("حدد السعر والعملة ومدة الاشتراك وعدد الموظفين. تقدر تحفظ مسودة من غير سعر، وتفعّلها بعد تحديده. تغيير السعر يُطبق على طلبات الدفع الجديدة فقط؛ الطلبات السابقة تحتفظ بسعرها.")} />
    {data && !data.gateway_ready && <Alert type="warning" showIcon style={{ marginBottom: 16 }} message={t("الدفع الإلكتروني غير موصول حاليًا")} description={t("تقدر تجهّز الأسعار وتحفظها. لم يبدأ أي تحصيل أو خصم تلقائي.")} />}
    {data && !data.can_manage && <Alert style={{ marginBottom: 16 }} message={t("تعديل الأسعار متاح لمسؤول تأجير النظام فقط")} />}
    {data?.subscription && <Card style={{ marginBottom: 16 }}><Typography.Text>{t("الاشتراك")}{' '}{data.subscription.active ? t("ساري") : t("منتهي")} {' '}{t("حتى")}{' '}{new Date(data.subscription.ends_at).toLocaleDateString(isEn?'en-AE':'ar-AE')}</Typography.Text></Card>}
    {data?.access?.managed && <Card title={t("ترخيص تشغيل الشركة")} style={{ marginBottom: 16 }} extra={data.can_manage && <Button onClick={() => { accessForm.setFieldsValue({ ...data.access, evaluation_until: data.access?.evaluation_until ? dayjs(data.access.evaluation_until) : null }); setAccessOpen(true); }}>{t("إدارة الترخيص")}</Button>}>
      <Tag color={data.access.active ? 'green' : 'gold'}>{data.access.active ? t("التشغيل متاح") : t("العرض والتنزيل فقط")}</Tag>
      <Typography.Text>{({ owned: t("نسخة مباعة"), rental: t("اشتراك تأجير"), evaluation: t("نسخة تجربة"), unconfigured: t("لم يُجهز") } as Record<string, string>)[data.access.mode]}</Typography.Text>
      {data.access.reason && <div>{systemText(data.access.reason)}</div>}
    </Card>}
    <Table<Plan> rowKey="id" loading={loading} dataSource={data?.plans || []} scroll={{ x: 650 }} pagination={false}
      locale={{ emptyText: <Empty description={t("لسه مفيش خطط أو أسعار محددة")} /> }} columns={[
        { title: t("الخطة"), dataIndex: 'name' },
        { title: t("السعر"), render: (_, p) => p.amount === null ? t("لم يُحدد") : `${Number(p.amount).toLocaleString(isEn?'en-AE':'ar-AE')} ${p.currency}` },
        { title: t("المدة بالشهور"), dataIndex: 'months' },
        { title: t("عدد الموظفين"), dataIndex: 'seats' },
        { title: t("الحالة"), render: (_, p) => <Tag color={p.active ? 'green' : 'default'}>{p.active ? t("مفعلة") : t("مسودة / متوقفة")}</Tag> },
        { title: t("إدارة"), render: (_, p) => data?.can_manage ? <Button onClick={() => edit(p)}>{t("تعديل")}</Button> : '—' },
      ]} />
    <Modal title={editing ? t("تعديل الخطة") : t("خطة جديدة")} open={editing !== undefined} onCancel={() => setEditing(undefined)} okText={t("حفظ")} cancelText={t("إلغاء")} confirmLoading={busy}
      onOk={() => form.validateFields().then(values => run(() => api(editing ? `/api/billing/rental/plans/${editing.id}` : '/api/billing/rental/plans', {
        method: editing ? 'PUT' : 'POST', body: { ...values, version: editing?.version },
      }), t("تم حفظ الخطة"), () => { setEditing(undefined); reload(); })).catch(() => undefined)}>
      <Form form={form} layout="vertical">
        <Form.Item name="name" label={t("اسم الخطة")} rules={[{ required: true, whitespace: true, max: 100, message: t("اكتب اسم الخطة حتى 100 حرف") }]}><Input maxLength={100} /></Form.Item>
        <Form.Item name="amount" label={t("السعر — أنت اللي تحدده")} dependencies={['active']} rules={[({ getFieldValue }) => ({ validator(_, value) { return getFieldValue('active') && !(Number(value) > 0) ? Promise.reject(new Error(t("حدد السعر قبل تفعيل الخطة"))) : Promise.resolve(); } })]}><InputNumber min={0.01} max={1000000} precision={2} placeholder={t("اكتب السعر")} style={{ width: '100%' }} /></Form.Item>
        <Form.Item name="currency" label={t("العملة")} rules={[{ required: true }]}><Select options={['AED', 'USD', 'EUR', 'SAR', 'GBP'].map(value => ({ value, label: value }))} /></Form.Item>
        <Form.Item name="months" label={t("مدة الاشتراك بالشهور")} rules={[{ required: true, type: 'integer', min: 1, max: 36 }]}><InputNumber min={1} max={36} precision={0} style={{ width: '100%' }} /></Form.Item>
        <Form.Item name="seats" label={t("عدد حسابات الموظفين")} rules={[{ required: true, type: 'integer', min: 1, max: 10000 }]}><InputNumber min={1} max={10000} precision={0} style={{ width: '100%' }} /></Form.Item>
        <Form.Item name="active" label={t("الخطة مفعلة")} valuePropName="checked"><Switch /></Form.Item>
      </Form>
    </Modal>
    <Modal title={t("إدارة ترخيص الشركة")} open={accessOpen} onCancel={() => setAccessOpen(false)} okText={t("حفظ")} cancelText={t("إلغاء")} confirmLoading={busy}
      onOk={() => accessForm.validateFields().then(values => run(() => api('/api/billing/rental/access', { method: 'PUT', body: { ...values, evaluation_until: values.mode === 'evaluation' ? values.evaluation_until?.toISOString() : null, version: data?.access?.version } }), t("تم حفظ حالة الترخيص"), () => { setAccessOpen(false); reload(); })).catch(() => undefined)}>
      <Form form={accessForm} layout="vertical">
        <Form.Item name="mode" label={t("نوع الترخيص")} rules={[{ required: true }]}><Select options={[{ value: 'owned', label: t("بيع نسخة") }, { value: 'rental', label: t("اشتراك تأجير") }, { value: 'evaluation', label: t("نسخة تجربة") }]} /></Form.Item>
        <Form.Item noStyle shouldUpdate={(a, b) => a.mode !== b.mode}>{({ getFieldValue }) => getFieldValue('mode') === 'evaluation' && <Form.Item name="evaluation_until" label={t("نهاية التجربة")} extra={t("التاريخ والساعة بتوقيت جهازك")} rules={[{ required: true }]}><DatePicker showTime style={{ width: '100%' }} /></Form.Item>}</Form.Item>
        <Form.Item name="suspended" label={t("إيقاف التعديل والتنفيذ")} valuePropName="checked"><Switch /></Form.Item>
        <Form.Item name="reason" label={t("سبب الإيقاف")}><Input maxLength={300} /></Form.Item>
        <Typography.Text type="secondary">{t("البيع يتيح التشغيل المستمر. التأجير يعتمد على اشتراك مدفوع ومؤكد. الإيقاف وانتهاء المدة يحافظان على البيانات للعرض والتنزيل.")}</Typography.Text>
      </Form>
    </Modal>
  </>;
}
