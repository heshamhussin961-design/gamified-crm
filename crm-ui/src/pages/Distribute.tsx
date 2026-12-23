import { t } from '../i18n';
import { useState } from 'react';
import { Alert, Button, Card, Checkbox, Col, Form, Input, InputNumber, Modal, Popconfirm, Row, Select, Switch, Table, Tabs, Tag } from 'antd';
import { DeleteOutlined, PlusOutlined } from '@ant-design/icons';
import { api } from '../api';
import { Err, Kpis, PageTitle, useAction, useApi } from '../hooks';
import { useEmployees } from './shared';
import { LeadBatchProgress } from '../components/LeadBatchProgress';

/** توزيع الليدز: أوتوماتيك بالدور، أو شريحة لموظف بعينه، وقواعد التدوير. */
export function DistributePage() {
  const pool = useApi<any>('/api/lead-pool?per_page=1');
  return (
    <>
      <PageTitle title={t('توزيع الليدز')} sub={t('الليدز اللي مش عند حد، إزاي تتقسم على الفريق')} />
      <Kpis loading={pool.loading} items={[[t('ليدز مستنية توزيع'), pool.data?.total ?? 0]]} />
      <LeadBatchProgress />
      <Card>
        <Tabs defaultActiveKey={new URLSearchParams(location.search).get('tab') === 'rules' ? 'rules' : 'auto'} items={[
          { key: 'auto', label: t('توزيع بالدور'), children: <AutoTab onDone={pool.reload} /> },
          { key: 'range', label: t('شريحة لموظف'), children: <RangeTab onDone={pool.reload} /> },
          { key: 'rules', label: t('قواعد التدوير'), children: <RotationTab /> },
        ]} />
      </Card>
    </>
  );
}

function ProjectSelect(props: any) {
  const projects = useApi<any>('/api/projects');
  return <Select allowClear placeholder={t('كل الليدز')} {...props} options={(projects.data?.projects || []).map((p: any) => ({ value: p.id, label: p.name }))} />;
}

function AutoTab({ onDone }: { onDone: () => void }) {
  const { run, busy } = useAction();
  const batches = useApi<any>('/api/lead-batches');
  if (batches.data?.enabled) return <>
    <Alert type="info" message={t('الدفعة التالية تفتح بعد تسجيل نتائج الـ٥٠. التحديث يحافظ على الحد والأولوية للإعلانات الجديدة.')} style={{ marginBottom: 16 }} />
    <Button loading={busy} onClick={() => run(() => api('/api/leads/bulk-assign', { method: 'POST', body: {} }), t('تم تحديث دفعات الليدز'), onDone)}>{t('تحديث الدفعات')}</Button>
  </>;
  return (
    <>
      <Alert type="info" showIcon style={{ marginBottom: 16 }} message={t('بيوزّع على مندوبي المبيعات النشطين بالدور. لو الفريق مفيهوش مندوبين، مفيش حاجة هتتوزّع.')} />
      <Form layout="vertical" style={{ maxWidth: 480 }} initialValues={{ limit: 100 }}
        onFinish={(v) => run(() => api('/api/leads/bulk-assign', { method: 'POST', body: v }), t('التوزيع خلص ✅'), onDone)}>
        <Form.Item name="project_id" label={t('الحملة (اختياري)')}><ProjectSelect /></Form.Item>
        <Form.Item name="limit" label={t('أقصى عدد')}><InputNumber min={1} max={5000} style={{ width: '100%' }} /></Form.Item>
        <Button type="primary" htmlType="submit" loading={busy}>{t('وزّع دلوقتي')}</Button>
      </Form>
    </>
  );
}

function RangeTab({ onDone }: { onDone: () => void }) {
  const emps = useEmployees();
  const { run, busy } = useAction();
  return (
    <Form layout="vertical" style={{ maxWidth: 480 }} initialValues={{ start: 1, end: 50 }}
      onFinish={(v) => run(() => api('/api/leads/assign-range', { method: 'POST', body: v }), t('الشريحة اتوزّعت ✅'), onDone)}>
      <Form.Item name="employee_id" label={t('الموظف')} rules={[{ required: true, message: t('اختار موظف') }]}>
        <Select showSearch optionFilterProp="label" options={emps.map((e) => ({ value: e.id, label: e.full_name }))} />
      </Form.Item>
      <Row gutter={12}>
        <Col span={12}><Form.Item name="start" label={t('من ليد رقم')}><InputNumber min={1} style={{ width: '100%' }} /></Form.Item></Col>
        <Col span={12}><Form.Item name="end" label={t('لحد ليد رقم')}><InputNumber min={1} style={{ width: '100%' }} /></Form.Item></Col>
      </Row>
      <Form.Item name="project_id" label={t('الحملة (اختياري)')}><ProjectSelect /></Form.Item>
      <Button type="primary" htmlType="submit" loading={busy}>{t('وزّع الشريحة')}</Button>
    </Form>
  );
}

const METHOD: Record<string, string> = { round_robin: t('بالدور'), weighted: t('حسب الأداء'), random: t('عشوائي') };

function RotationTab() {
  const { data, error, loading, reload } = useApi<any>('/api/rotation-rules');
  const emps = useEmployees();
  const { run, busy } = useAction();
  const [open, setOpen] = useState(false);
  const [form] = Form.useForm();
  return (
    <>
      <Err error={error} />
      <Button type="primary" icon={<PlusOutlined />} style={{ marginBottom: 12 }} onClick={() => setOpen(true)}>{t('قاعدة جديدة')}</Button>
      <Table rowKey="id" loading={loading} dataSource={data?.rules || []}
        columns={[
          { title: t('القاعدة'), dataIndex: 'name' },
          { title: t('الطريقة'), dataIndex: 'method', render: (v) => METHOD[v] || v },
          { title: t('الموظفين'), dataIndex: 'agents', render: (v: string[]) => (v || []).map((id) => <Tag key={id}>{emps.find((e) => e.id === id)?.full_name || '—'}</Tag>) },
          { title: t('شغّالة'), dataIndex: 'active', render: (v, r: any) => <Switch checked={v} onChange={(active) => run(() => api(`/api/rotation-rules/${r.id}`, { method: 'PATCH', body: { active } }), undefined, reload)} /> },
          {
            title: '', width: 60, render: (_, r: any) => (
              <Popconfirm title={t('نمسح القاعدة؟')} okText={t('مسح')} cancelText={t('لأ')} onConfirm={() => run(() => api(`/api/rotation-rules/${r.id}`, { method: 'DELETE' }), t('اتمسحت'), reload)}>
                <Button type="text" danger size="small" icon={<DeleteOutlined />} />
              </Popconfirm>
            ),
          },
        ]} />
      <Modal title={t('قاعدة تدوير جديدة')} open={open} onCancel={() => setOpen(false)} okText={t('حفظ')} cancelText={t('إلغاء')} confirmLoading={busy}
        onOk={() => form.validateFields().then((v) => run(() => api('/api/rotation-rules', { method: 'POST', body: v }), t('اتضافت ✅'),
          () => { form.resetFields(); setOpen(false); reload(); }))}>
        <Form form={form} layout="vertical" initialValues={{ method: 'round_robin' }}>
          <Form.Item name="name" label={t('اسم القاعدة')} rules={[{ required: true }]}><Input /></Form.Item>
          <Form.Item name="method" label={t('الطريقة')}><Select options={Object.entries(METHOD).map(([value, label]) => ({ value, label }))} /></Form.Item>
          <Form.Item name="agents" label={t('الموظفين')} rules={[{ required: true, message: t('اختار موظف واحد على الأقل') }]}>
            <Checkbox.Group options={emps.map((e) => ({ value: e.id, label: e.full_name }))} />
          </Form.Item>
        </Form>
      </Modal>
    </>
  );
}
