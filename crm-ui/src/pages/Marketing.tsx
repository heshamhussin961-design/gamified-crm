import { t } from '../i18n';
import { useState } from 'react';
import {
  Alert, App, Button, Card, Col, DatePicker, Descriptions, Drawer, Form, Input, InputNumber, Modal, Popconfirm, Row, Select, Space, Switch, Table, Tabs, Tag, Typography,
} from 'antd';
import { CopyOutlined, DeleteOutlined, DownloadOutlined, EditOutlined, LinkOutlined, PlusOutlined } from '@ant-design/icons';
import dayjs from 'dayjs';
import { api, STATUS } from '../api';
import { d, Err, Kpis, money, PageTitle, useAction, useApi } from '../hooks';
import { useEmployees } from './shared';

const META_STATUS: Record<string, { label: string; color: string }> = {
  ACTIVE: { label: t('شغّالة'), color: 'green' }, PAUSED: { label: t('متوقفة'), color: 'default' },
  ARCHIVED: { label: t('مؤرشفة'), color: 'default' }, DELETED: { label: t('ممسوحة'), color: 'red' },
  IN_PROCESS: { label: t('بتتراجع'), color: 'gold' }, WITH_ISSUES: { label: t('فيها مشكلة'), color: 'red' },
  CAMPAIGN_PAUSED: { label: t('متوقفة'), color: 'default' },
};
const PLATFORM: Record<string, string> = { facebook: t('فيسبوك'), instagram: t('إنستجرام'), google: t('جوجل'), tiktok: t('تيك توك'), snapchat: t('سناب شات'), linkedin: t('لينكدإن'), other: t('أخرى') };
const CAMP_STATUS: Record<string, { label: string; color: string }> = {
  active: { label: t('شغّالة'), color: 'green' }, paused: { label: t('متوقفة'), color: 'default' }, completed: { label: t('خلصت'), color: 'blue' }, draft: { label: t('مسودة'), color: 'gold' },
};

/** الإعلانات: ميتا الحقيقي + الحملات المتتبّعة يدوي. */
export function AdsPage() {
  return (
    <>
      <PageTitle title={t('الإعلانات')} />
      <Card><Tabs items={[
        { key: 'meta', label: t('حساب ميتا'), children: <MetaLive /> },
        { key: 'tracked', label: t('الحملات المتتبّعة'), children: <Tracked /> },
      ]} /></Card>
    </>
  );
}

function MetaLive() {
  const sum = useApi<any>('/api/admin/ads/live-summary');
  const live = useApi<any>('/api/admin/ads/live');
  const channels = useApi<any>('/api/wa/channel-status');
  const { run, busy } = useAction();
  const { message } = App.useApp();
  const [open, setOpen] = useState<string | null>(null);
  const s = sum.data?.summary || {};
  return (
    <>
      <Err error={sum.error || live.error} />
      <Alert showIcon type="info" style={{ marginBottom: 12 }}
        message={t('نتائج ميتا ليست عدد الليدز التي وصلت إلى النظام')}
        description={t('سحب الفورمات يجلب نماذج فيسبوك فقط. إعلانات واتساب تحتاج ربط رقم وجهة الإعلان ليستقبل النظام رسائل العملاء.')} />
      {channels.data && channels.data.qr_connected === 0 && channels.data.official?.state !== 'configured' &&
        <Alert type="warning" showIcon style={{ marginBottom: 12 }} message={t('لا يوجد رقم واتساب متصل لاستقبال ليدز الإعلانات')}
          action={<Button href="/app/whatsapp">{t('ربط واتساب')}</Button>} />}
      {sum.data?.configured === false && <Alert type="warning" showIcon style={{ marginBottom: 16 }} message={t(t('حساب الإعلانات مش متوصّل'))} />}
      <Space style={{ marginBottom: 12 }}>
        <Button icon={<DownloadOutlined />} loading={busy} onClick={() => run(() => api('/api/admin/ads/pull-leads', { method: 'POST', body: { days: 30 } }), t('اتسحبت ليدز الفورم ✅'))}>{t('اسحب ليدز الفورم (٣٠ يوم)')}</Button>
      </Space>
      <Kpis loading={sum.loading} items={[
        [t('الصرف (٣٠ يوم)'), money(s.spend)], [t('ليدز حسب ميتا'), s.leads ?? 0], [t('تكلفة الليد'), money(s.cost_per_lead)], [t('الوصول'), (s.reach ?? 0).toLocaleString()],
      ]} />
      <Table rowKey="id" loading={live.loading} dataSource={live.data?.campaigns || []} scroll={{ x: 800 }}
        onRow={(r: any) => ({ onClick: (e) => { if (!(e.target as HTMLElement).closest('button,.ant-switch')) setOpen(r.id); }, style: { cursor: 'pointer' } })}
        columns={[
          { title: t('الحملة'), dataIndex: 'name' },
          { title: t('الحالة'), dataIndex: 'effective_status', render: (v) => <Tag color={META_STATUS[v]?.color}>{META_STATUS[v]?.label || v}</Tag> },
          { title: t('الميزانية'), render: (_, r: any) => (r.budget ? `${money(r.budget)} ${r.budget_type === 'daily' ? t('يوميًا') : t('إجمالي')}` : '—') },
          { title: t('اتعملت'), dataIndex: 'created_time', render: d },
          {
            title: t('تشغيل'), render: (_, r: any) => (
              <Popconfirm title={r.status === 'ACTIVE' ? t('نوقف الحملة؟') : t('نشغّل الحملة؟')} description={r.status === 'ACTIVE' ? undefined : t('⚠️ التشغيل بيبدأ صرف فلوس حقيقية فورًا')}
                okText={t('أيوه')} cancelText={t('لأ')}
                onConfirm={() => run(() => api(`/api/admin/ads/${r.id}/status`, { method: 'POST', body: { active: r.status !== 'ACTIVE' } }), r.status === 'ACTIVE' ? t('الحملة وقفت') : t('الحملة اشتغلت'), live.reload)}>
                <Switch aria-label={t('تشغيل حملة {0}', r.name || r.id)} checked={r.status === 'ACTIVE'} />
              </Popconfirm>
            ),
          },
          {
            title: '', width: 60, render: (_, r: any) => (
              <Button size="small" type="text" icon={<CopyOutlined />} title={t('نسخة')} onClick={() => {
                let name = t('{0} - نسخة', r.name);
                Modal.confirm({
                  title: t('نسخة من الحملة'), content: <Input defaultValue={name} onChange={(e) => { name = e.target.value; }} />, okText: t('انسخ'), cancelText: t('إلغاء'),
                  onOk: () => run(() => api(`/api/admin/ads/live/${r.id}/duplicate`, { method: 'POST', body: { name } }), t('النسخة اتعملت (متوقفة) ✅'), live.reload),
                });
              }} />
            ),
          },
        ]} />
      <LiveDetail id={open} onClose={() => setOpen(null)} onCopyLink={(txt) => { navigator.clipboard.writeText(txt); message.success(t('اتنسخ')); }} />
    </>
  );
}

function LiveDetail({ id, onClose }: { id: string | null; onClose: () => void; onCopyLink: (t: string) => void }) {
  const { data, loading } = useApi<any>(id ? `/api/admin/ads/live/${id}` : null);
  const c = data?.campaign;
  const ins = c?.insights || {};
  return (
    <Drawer open={!!id} onClose={onClose} width={560} title={c?.name || t('الحملة')} loading={loading}>
      {c && <>
        <Descriptions column={1} bordered size="small">
          <Descriptions.Item label={t('الحالة')}><Tag color={META_STATUS[c.effective_status]?.color}>{META_STATUS[c.effective_status]?.label || c.effective_status}</Tag></Descriptions.Item>
          <Descriptions.Item label={t('الهدف')}>{c.objective}</Descriptions.Item>
          <Descriptions.Item label={t(t('الميزانية'))}>{c.budget ? `${money(c.budget)} ${c.budget_type === 'daily' ? t('يوميًا') : ''}` : '—'}</Descriptions.Item>
          <Descriptions.Item label={t('البداية')}>{d(c.start_time)}</Descriptions.Item>
          <Descriptions.Item label={t('الصرف')}>{money(ins.spend)}</Descriptions.Item>
          <Descriptions.Item label={t('الظهور')}>{ins.impressions ?? '—'}</Descriptions.Item>
          <Descriptions.Item label={t('الضغطات')}>{ins.clicks ?? '—'}</Descriptions.Item>
          <Descriptions.Item label={t('الليدز')}>{ins.leads ?? '—'}</Descriptions.Item>
        </Descriptions>
        <Typography.Title level={5} style={{ marginTop: 16 }}>{t('المجموعات الإعلانية')}</Typography.Title>
        <Table size="small" rowKey="id" pagination={false} dataSource={c.adsets || []}
          columns={[{ title: t('الاسم'), dataIndex: 'name' }, { title: t('الحالة'), dataIndex: 'effective_status', render: (v) => META_STATUS[v]?.label || v },
            { title: t('الميزانية'), render: (_, r: any) => money(r.daily_budget || r.lifetime_budget || r.budget) }]} />
      </>}
    </Drawer>
  );
}

function Tracked() {
  const { data, error, loading, reload } = useApi<any>('/api/admin/ads?per_page=100');
  const dash = useApi<any>('/api/admin/ads/dashboard');
  const { run } = useAction();
  const { message } = App.useApp();
  const [edit, setEdit] = useState<any | null>(null);
  const [sel, setSel] = useState<React.Key[]>([]);
  const k = dash.data || {};
  return (
    <>
      <Err error={error} />
      <Kpis loading={dash.loading} items={[[t('الحملات'), k.total_campaigns ?? 0], [t('المصروف'), money(k.total_spent)], [t('الليدز'), k.total_leads ?? 0], [t('تكلفة الليد'), money(k.cpl)]]} />
      <Space style={{ marginBottom: 12 }} wrap>
        <Button type="primary" icon={<PlusOutlined />} onClick={() => setEdit({})}>{t('حملة جديدة')}</Button>
        {!!sel.length && (
          <Popconfirm title={t('نمسح {0} حملة؟', sel.length)} okText={t('مسح')} cancelText={t('لأ')}
            onConfirm={() => run(() => api('/api/admin/ads/delete-multiple', { method: 'POST', body: { ids: sel } }), t('اتمسحوا'), () => { setSel([]); reload(); })}>
            <Button danger icon={<DeleteOutlined />}>{t(t('مسح المحدد ({0})'), sel.length)}</Button>
          </Popconfirm>
        )}
      </Space>
      <Table rowKey="id" loading={loading} dataSource={data?.campaigns || []} scroll={{ x: 900 }} rowSelection={{ selectedRowKeys: sel, onChange: setSel }}
        columns={[
          { title: t('الحملة'), dataIndex: 'name' },
          { title: t('المنصة'), dataIndex: 'platform', render: (v) => PLATFORM[v] || v },
          { title: t('الحالة'), dataIndex: 'status', render: (v) => <Tag color={CAMP_STATUS[v]?.color}>{CAMP_STATUS[v]?.label || v}</Tag> },
          { title: t('الميزانية'), dataIndex: 'budget', render: money },
          { title: t('المصروف'), dataIndex: 'spent', render: money },
          { title: t('ليدز'), render: (_, r: any) => r.leads_count ?? r.webhook_leads_count ?? 0 },
          {
            title: '', width: 120, render: (_, r: any) => <Space size={0}>
              <Button size="small" type="text" icon={<EditOutlined />} onClick={() => setEdit(r)} />
              <Button size="small" type="text" icon={<LinkOutlined />} title={t('رابط استقبال الليدز')} onClick={() => run(async () => {
                const x = await api<any>(`/api/admin/ads/${r.id}/webhook`, { method: 'POST' });
                navigator.clipboard.writeText(x.webhook_url); message.success(t('رابط الاستقبال اتنسخ'));
              })} />
              <Popconfirm title={t('نمسح الحملة؟')} okText={t('مسح')} cancelText={t('لأ')} onConfirm={() => run(() => api(`/api/admin/ads/${r.id}`, { method: 'DELETE' }), t('اتمسحت'), reload)}>
                <Button size="small" type="text" danger icon={<DeleteOutlined />} />
              </Popconfirm>
            </Space>,
          },
        ]} />
      <CampaignForm value={edit} onClose={() => setEdit(null)} onDone={() => { reload(); dash.reload(); }} />
    </>
  );
}

function CampaignForm({ value, onClose, onDone }: { value: any | null; onClose: () => void; onDone: () => void }) {
  const [form] = Form.useForm();
  const { run, busy } = useAction();
  const projects = useApi<any>(value ? '/api/projects' : null);
  const emps = useEmployees();
  const isEdit = !!value?.id;
  return (
    <Modal title={isEdit ? t('تعديل الحملة') : t('حملة جديدة')} open={!!value} onCancel={onClose} okText={t('حفظ')} cancelText={t('إلغاء')} confirmLoading={busy} width={680} destroyOnHidden
      afterOpenChange={(o) => o && form.setFieldsValue({ platform: 'facebook', status: 'active', ...value,
        start_date: value?.start_date ? dayjs(value.start_date) : undefined, end_date: value?.end_date ? dayjs(value.end_date) : undefined })}
      onOk={() => form.submit()}>
      <Form form={form} layout="vertical" onFinish={(v) => run(() => api(isEdit ? `/api/admin/ads/${value.id}` : '/api/admin/ads', {
        method: isEdit ? 'PATCH' : 'POST',
        body: { ...v, start_date: v.start_date?.format('YYYY-MM-DD') || null, end_date: v.end_date?.format('YYYY-MM-DD') || null },
      }), t('اتحفظت ✅'), () => { onDone(); onClose(); })}>
        <Row gutter={12}>
          <Col xs={24} sm={12}><Form.Item name="name" label={t('اسم الحملة')} rules={[{ required: true }]}><Input /></Form.Item></Col>
          <Col xs={12} md={6}><Form.Item name="platform" label={t('المنصة')}><Select options={Object.entries(PLATFORM).map(([value, label]) => ({ value, label }))} /></Form.Item></Col>
          <Col xs={12} md={6}><Form.Item name="status" label={t('الحالة')}><Select options={Object.entries(CAMP_STATUS).map(([value, s]) => ({ value, label: s.label }))} /></Form.Item></Col>
          <Col xs={24} sm={12}><Form.Item name="owner_employee_id" label={t('صاحب الإعلان (الليدز تروحله)')} extra={t('فاضي = تتوزّع على الفريق')}>
            <Select allowClear showSearch optionFilterProp="label" options={emps.map((e: any) => ({ value: e.id, label: e.full_name }))} /></Form.Item></Col>
          <Col xs={24} sm={12}><Form.Item name="project_id" label={t('تبع أنهي حملة داخلية')}><Select allowClear options={(projects.data?.projects || []).map((p: any) => ({ value: p.id, label: p.name }))} /></Form.Item></Col>
          <Col xs={24} sm={12}><Form.Item name="platform_campaign_id" label={t('رقم الحملة على المنصة')}><Input dir="ltr" /></Form.Item></Col>
          <Col xs={12} md={6}><Form.Item name="budget" label={t('الميزانية')}><InputNumber min={0} style={{ width: '100%' }} /></Form.Item></Col>
          <Col xs={12} md={6}><Form.Item name="spent" label={t('المصروف')}><InputNumber min={0} style={{ width: '100%' }} /></Form.Item></Col>
          <Col xs={12} md={6}><Form.Item name="impressions" label={t('الظهور')}><InputNumber min={0} style={{ width: '100%' }} /></Form.Item></Col>
          <Col xs={12} md={6}><Form.Item name="clicks" label={t('الضغطات')}><InputNumber min={0} style={{ width: '100%' }} /></Form.Item></Col>
          <Col xs={24} sm={12}><Form.Item name="start_date" label={t('البداية')}><DatePicker style={{ width: '100%' }} /></Form.Item></Col>
          <Col xs={24} sm={12}><Form.Item name="end_date" label={t('النهاية')}><DatePicker style={{ width: '100%' }} /></Form.Item></Col>
          <Col xs={24} sm={12} md={8}><Form.Item name="utm_source" label="utm_source"><Input dir="ltr" /></Form.Item></Col>
          <Col xs={24} sm={12} md={8}><Form.Item name="utm_medium" label="utm_medium"><Input dir="ltr" /></Form.Item></Col>
          <Col xs={24} sm={12} md={8}><Form.Item name="utm_campaign" label="utm_campaign"><Input dir="ltr" /></Form.Item></Col>
        </Row>
        <Form.Item name="notes" label={t('ملاحظات')}><Input.TextArea autoSize={{ minRows: 2 }} /></Form.Item>
      </Form>
    </Modal>
  );
}

/** الحملات الداخلية (projects) — بتتربط بيها الليدز والتوزيع. */
export function CampaignsPage() {
  const { data, error, loading, reload } = useApi<any>('/api/projects');
  const { run, busy } = useAction();
  const [open, setOpen] = useState(false);
  const [stats, setStats] = useState<any | null>(null);
  const [form] = Form.useForm();
  return (
    <>
      <PageTitle title={t('الحملات')} sub={t('تجميع الليدز حسب الحملة عشان تتابع وتوزّع كل حملة لوحدها')}
        extra={<Button type="primary" icon={<PlusOutlined />} onClick={() => setOpen(true)}>{t('حملة جديدة')}</Button>} />
      <Err error={error} />
      <Table rowKey="id" loading={loading} dataSource={data?.projects || []}
        onRow={(r: any) => ({ onClick: (e) => { if (!(e.target as HTMLElement).closest('button')) run(async () => setStats({ p: r, s: await api<any>(`/api/projects/${r.id}/stats`) })); }, style: { cursor: 'pointer' } })}
        columns={[
          { title: t('الحملة'), dataIndex: 'name' },
          { title: t('الكود'), dataIndex: 'slug', render: (v) => <code>{v}</code> },
          { title: t('اتعملت'), dataIndex: 'created_at', render: d },
          {
            title: '', width: 60, render: (_, r: any) => (
              <Popconfirm title={t('نمسح الحملة؟')} okText={t('مسح')} cancelText={t('لأ')} onConfirm={() => run(() => api(`/api/projects/${r.id}`, { method: 'DELETE' }), t('اتمسحت'), reload)}>
                <Button type="text" danger size="small" icon={<DeleteOutlined />} />
              </Popconfirm>
            ),
          },
        ]} />
      <Modal title={t('حملة جديدة')} open={open} onCancel={() => { form.resetFields(); setOpen(false); }} okText={t('حفظ')} cancelText={t('إلغاء')} confirmLoading={busy}
        onOk={() => form.submit()}>
        <Form form={form} layout="vertical" onFinish={(v) => run(() => api('/api/projects', { method: 'POST', body: v }), t('الحملة اتضافت ✅'),
          () => { form.resetFields(); setOpen(false); reload(); })}>
          <Form.Item name="name" label={t('اسم الحملة')} rules={[{ required: true, message: t('الاسم مطلوب') }]}><Input /></Form.Item>
          <Form.Item name="slug" label={t('كود قصير (إنجليزي)')} rules={[{ required: true, pattern: /^[a-z0-9-]+$/, message: t('حروف إنجليزي صغيرة وأرقام وشرطة بس') }]}>
            <Input dir="ltr" placeholder="crm-clinics-sep" />
          </Form.Item>
        </Form>
      </Modal>
      <Drawer open={!!stats} onClose={() => setStats(null)} title={stats?.p?.name} width={480}>
        {stats && <Descriptions column={1} bordered size="small">
          <Descriptions.Item label={t('كل الليدز')}>{stats.s?.total_leads ?? 0}</Descriptions.Item>
          {Object.entries(stats.s?.by_status || {}).map(([k, v]) => <Descriptions.Item key={k} label={STATUS[k]?.label || k}>{String(v)}</Descriptions.Item>)}
        </Descriptions>}
      </Drawer>
    </>
  );
}
