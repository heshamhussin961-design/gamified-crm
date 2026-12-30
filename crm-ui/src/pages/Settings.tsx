import { t } from '../i18n';
import { Link } from 'react-router';
import { useState } from 'react';
import { Avatar, Button, Card, Checkbox, Descriptions, Form, Input, Modal, Popconfirm, Select, Space, Switch, Table, Tabs, Tag, Typography, Upload } from 'antd';
import { isAdmin, useMe } from '../me';
import { PersonalRecord } from '../components/Records';
import { Quests } from './Game';
import { enablePush } from '../push';
import { DeleteOutlined, PlusOutlined, SendOutlined } from '@ant-design/icons';
import { api } from '../api';
import { ago, dt, Err, Kpis, PageTitle, useAction, useApi } from '../hooks';
import { ROLE } from '../labels';

const FIELD_TYPES: Record<string, string> = { text: t('نص'), number: t('رقم'), date: t('تاريخ'), select: t('اختيار من قايمة'), boolean: t('أيوه/لأ') };
const ENTITY: Record<string, string> = { lead: t('الليدز'), transaction: t('الصفقات'), employee: t('الموظفين') };

/** حقول مخصصة تتضاف على الليدز/الصفقات/الموظفين. */
export function CustomFieldsPage() {
  const [entity, setEntity] = useState('lead');
  const { data, error, loading, reload } = useApi<any>(`/api/custom-fields?entity_type=${entity}`);
  const { run, busy } = useAction();
  const [open, setOpen] = useState(false);
  const [form] = Form.useForm();
  const type = Form.useWatch('field_type', form);
  return (
    <>
      <PageTitle title={t('حقول مخصصة')} extra={<Button type="primary" icon={<PlusOutlined />} onClick={() => setOpen(true)}>{t('حقل جديد')}</Button>} />
      <Err error={error} />
      <Select style={{ width: 180, marginBottom: 12 }} value={entity} onChange={setEntity}
        options={Object.entries(ENTITY).map(([value, label]) => ({ value, label }))} />
      <Table rowKey="id" loading={loading} dataSource={data?.fields || []}
        columns={[
          { title: t('الحقل'), dataIndex: 'field_label' },
          { title: t('الاسم الداخلي'), dataIndex: 'field_name', render: (v) => <code>{v}</code> },
          { title: t('النوع'), dataIndex: 'field_type', render: (v) => FIELD_TYPES[v] || v },
          { title: t('إجباري'), dataIndex: 'required', render: (v) => (v ? t('أيوه') : t('لأ')) },
          {
            title: '', width: 60, render: (_, r: any) => (
              <Popconfirm title={t('نمسح الحقل؟')} okText={t('مسح')} cancelText={t('لأ')}
                onConfirm={() => run(() => api(`/api/custom-fields/${r.id}`, { method: 'DELETE' }), t('اتمسح'), reload)}>
                <Button type="text" danger size="small" icon={<DeleteOutlined />} />
              </Popconfirm>
            ),
          },
        ]} />
      <Modal title={t('حقل جديد')} open={open} onCancel={() => setOpen(false)} okText={t('حفظ')} cancelText={t('إلغاء')} confirmLoading={busy}
        onOk={() => form.submit()}>
        <Form form={form} layout="vertical" initialValues={{ field_type: 'text', required: false }} onFinish={(v) => run(() => api('/api/custom-fields', {
          method: 'POST',
          body: { ...v, entity_type: entity, options: v.options ? String(v.options).split(/[,،\n]/).map((s: string) => s.trim()).filter(Boolean) : undefined },
        }), t('الحقل اتضاف ✅'), () => { form.resetFields(); setOpen(false); reload(); })}>
          <Form.Item name="field_label" label={t('اسم الحقل')} rules={[{ required: true, message: t('مطلوب') }]}><Input /></Form.Item>
          <Form.Item name="field_name" label={t('الاسم الداخلي (إنجليزي)')} rules={[{ required: true, pattern: /^[a-z][a-z0-9_]*$/, message: t('حروف إنجليزي صغيرة وأرقام و _') }]}>
            <Input dir="ltr" placeholder="company_size" />
          </Form.Item>
          <Form.Item name="field_type" label={t('النوع')}><Select options={Object.entries(FIELD_TYPES).map(([value, label]) => ({ value, label }))} /></Form.Item>
          {type === 'select' && <Form.Item name="options" label={t(t('الاختيارات (مفصولة بفاصلة)'))}><Input.TextArea /></Form.Item>}
          <Form.Item name="required" valuePropName="checked"><Checkbox>{t('إجباري')}</Checkbox></Form.Item>
        </Form>
      </Modal>
    </>
  );
}

const EVENTS: Record<string, string> = {
  'lead.created': t('ليد جديد'), 'whatsapp.inbound': t('رسالة واتساب جاية'), deal_closed: t('صفقة اتقفلت'),
  employee_checkin: t('موظف سجّل حضور'), employee_outside_office: t('موظف برّه المكتب'),
};

/** وصلات الربط: السيستم يبعت أحداث لأنظمة تانية. */
export function WebhooksPage() {
  const { data, error, loading, reload } = useApi<any>('/api/webhooks');
  const { run, busy } = useAction();
  const [open, setOpen] = useState(false);
  const [form] = Form.useForm();
  return (
    <>
      <PageTitle title={t('وصلات الربط')} sub={t('السيستم بيبعت الأحداث دي لأي رابط تحطه (Zapier، n8n، نظام تاني)')}
        extra={<Button type="primary" icon={<PlusOutlined />} onClick={() => setOpen(true)}>{t('وصلة جديدة')}</Button>} />
      <Err error={error} />
      <Table rowKey="id" loading={loading} dataSource={data?.webhooks || []} scroll={{ x: 700 }}
        columns={[
          { title: t('الرابط'), dataIndex: 'url', render: (v) => <span dir="ltr" style={{ wordBreak: 'break-all' }}>{v}</span> },
          { title: t('الأحداث'), dataIndex: 'events', render: (v: string[]) => (v || []).map((e) => <Tag key={e}>{EVENTS[e] || e}</Tag>) },
          {
            title: t('شغّالة'), dataIndex: 'is_active', render: (v, r: any) => (
              <Switch aria-label={t('تفعيل وصلة {0}', r.id)} checked={v} onChange={(is_active) => run(() => api(`/api/webhooks/${r.id}`, { method: 'PATCH', body: { is_active } }), undefined, reload)} />
            ),
          },
          {
            title: '', width: 100, render: (_, r: any) => <Space>
              <Button aria-label={t('اختبار وصلة {0}', r.id)} size="small" type="text" icon={<SendOutlined />} title={t('تجربة')}
                onClick={() => run(() => api(`/api/webhooks/test/${r.id}`, { method: 'POST' }), t('اتبعت حدث تجربة'))} />
              <Popconfirm title={t('نمسح الوصلة؟')} okText={t('مسح')} cancelText={t('لأ')}
                onConfirm={() => run(() => api(`/api/webhooks/${r.id}`, { method: 'DELETE' }), t('اتمسحت'), reload)}>
                <Button aria-label={t('حذف وصلة {0}', r.id)} size="small" type="text" danger icon={<DeleteOutlined />} />
              </Popconfirm>
            </Space>,
          },
        ]} />
      <Modal title={t('وصلة جديدة')} open={open} onCancel={() => { form.resetFields(); setOpen(false); }} okText={t('حفظ')} cancelText={t('إلغاء')} confirmLoading={busy}
        onOk={() => form.submit()}>
        <Form form={form} layout="vertical" initialValues={{ events: ['lead.created'] }} onFinish={(v) => run(() => api('/api/webhooks', { method: 'POST', body: v }), t('اتضافت ✅'),
          () => { form.resetFields(); setOpen(false); reload(); })}>
          <Form.Item name="url" label={t('الرابط')} rules={[{ required: true, type: 'url', message: t('رابط https صحيح') }]}><Input dir="ltr" /></Form.Item>
          <Form.Item name="events" label={t('الأحداث')}><Checkbox.Group options={Object.entries(EVENTS).map(([value, label]) => ({ value, label }))} /></Form.Item>
          <Form.Item name="secret" label={t('كلمة سر للتوقيع (اختياري)')}><Input.Password dir="ltr" /></Form.Item>
        </Form>
      </Modal>
    </>
  );
}

/** قاعدة البيانات: عدد الصفوف في كل جدول + نسخة احتياطية. */
export function DatabasePage() {
  const { me } = useMe();
  const { data, error, loading } = useApi<any>('/api/admin/database/stats');
  const { run, busy } = useAction();
  const tables: any[] = (data?.tables || []).slice().sort((a: any, b: any) => b.count - a.count);
  return (
    <>
      <PageTitle title={t('قاعدة البيانات')} extra={
        <Popconfirm title={t('ناخد نسخة احتياطية دلوقتي؟')} okText={t('أيوه')} cancelText={t('لأ')}
          onConfirm={() => run(() => api('/api/admin/database/backup', { method: 'POST' }), t('النسخة اتعملت ✅'))}>
          <Button loading={busy}>{t('نسخة احتياطية')}</Button>
        </Popconfirm>} />
      <Popconfirm title={t('نمسح الأحداث الأقدم من ٩٠ يوم؟')} okText={t('امسح')} cancelText={t('لأ')}
        onConfirm={() => run(() => api('/api/admin/database/cleanup', { method: 'POST' }), t('اتنضفت ✅'))}>
        <Button style={{ marginBottom: 12 }} loading={busy}>{t('تنظيف الأحداث القديمة')}</Button>
      </Popconfirm>
      <Err error={error} />
      <Kpis loading={loading} items={[[t('الجداول'), tables.length], [t('إجمالي الصفوف'), tables.reduce((a, t) => a + (t.count || 0), 0).toLocaleString()]]} />
      <Table rowKey="name" loading={loading} dataSource={tables} size="small"
        columns={[{ title: t('الجدول'), dataIndex: 'name', render: (v) => <code>{v}</code> }, { title: t('الصفوف'), dataIndex: 'count' }]} />
      {isAdmin(me) && <Link to="/health">{t('متابعة النسخ الاحتياطي والرفع الخارجي')}</Link>}
    </>
  );
}

/** نسخ الأجهزة: مين فاتح نسخة قديمة من الواجهة. */
export function ClientVersionsPage() {
  const { data, error, loading } = useApi<any>('/api/admin/client-versions');
  return (
    <>
      <PageTitle title={t('نسخ الأجهزة')} sub={data ? t('النسخة الحالية {0}', data.current_build) : undefined} />
      <Err error={error} />
      <Kpis loading={loading} items={[[t('محدّثين'), data?.up_to_date ?? 0], [t('نسخة قديمة'), data?.outdated ?? 0]]} />
      <Table rowKey="id" loading={loading} dataSource={data?.employees || []}
        columns={[
          { title: t('الموظف'), dataIndex: 'full_name' },
          { title: t('الدور'), dataIndex: 'role', render: (v) => ROLE[v] || v },
          { title: t('النسخة'), dataIndex: 'up_to_date', render: (v) => (v ? <Tag color="green">{t('محدّثة')}</Tag> : <Tag color="red">{t('قديمة')}</Tag>) },
          { title: t('آخر ظهور'), dataIndex: 'last_seen_at', render: ago },
        ]} />
    </>
  );
}

const ACTIONS: Record<string, string> = {
  lead_delete: t('مسح ليد'), bulk_assign: t('توزيع ليدز'), ad_campaign_status: t('تشغيل/إيقاف حملة'), employee_update: t('تعديل موظف'),
};

/** سجل الأدمن: كل عملية إدارية مين عملها وإمتى. */
export function AuditPage() {
  const { data, error, loading } = useApi<any>('/api/admin/audit-log?limit=200');
  return (
    <>
      <PageTitle title={t('سجل الأدمن')} />
      <Err error={error} />
      <Table rowKey="id" loading={loading} dataSource={data?.entries || []} scroll={{ x: 800 }}
        expandable={{
          expandIcon: ({ expanded, record, onExpand }) => (
            <Button type="text" size="small" aria-expanded={expanded}
              aria-label={expanded ? t('إخفاء تفاصيل العملية {0}', record.id) : t('عرض تفاصيل العملية {0}', record.id)}
              onClick={(event) => onExpand(record, event)}>
              <span aria-hidden="true">{expanded ? '−' : '+'}</span>
            </Button>
          ),
          expandedRowRender: (r: any) => <pre style={{ margin: 0, whiteSpace: 'pre-wrap' }} dir="ltr">{r.details == null ? t('لا توجد تفاصيل إضافية') : JSON.stringify(r.details, null, 2)}</pre> }}
        columns={[
          { title: t('الوقت'), dataIndex: 'created_at', render: dt },
          { title: t('مين'), render: (_, r: any) => r.admin?.full_name || '—' },
          { title: t('العملية'), dataIndex: 'action', render: (v) => ACTIONS[v] || v },
          { title: t('على'), dataIndex: 'target_type' },
          { title: 'IP', dataIndex: 'ip_address', render: (v) => <span dir="ltr">{v}</span> },
        ]} />
    </>
  );
}

/** حسابي: بياناتي وصورتي، أرقامي، مرتبي، مهماتي، ملفي، والباسورد. */
/** لينكات الموظف لكل منصة: يحطها في البايو أو يرد بيها على الكومنتات — العميل بيتسجّل باسمه. */
function MyRefLinks() {
  const { data } = useApi<any>('/api/me/ref-links');
  if (!data) return null;
  return (
    <Card size="small" style={{ marginBottom: 16 }} title={t('لينكاتي على السوشيال ميديا')}
      extra={<Typography.Text type="secondary">{t('أي عميل يدخل من لينكك بيتسجّل باسمك')}</Typography.Text>}>
      {!data.whatsapp && <Typography.Paragraph type="warning">{t('واتساب الشركة لسه مش متربط — اللينكات هتشتغل أول ما يتربط.')}</Typography.Paragraph>}
      <Space direction="vertical" style={{ width: '100%' }}>
        {(data.links || []).map((l: any) => (
          <Typography.Text key={l.platform} copyable={{ text: l.url }}><b>{t(l.label)}:</b> <span dir="ltr">{l.url}</span></Typography.Text>
        ))}
      </Space>
    </Card>
  );
}

export function MyAccountPage() {
  const { me, reload } = useMe();
  const [days, setDays] = useState(30);
  const st = useApi<any>(`/api/me/stats?days=${days}`);
  const status = useApi<any>('/api/me/profile-status');
  const salary = useApi<any>('/api/me/salary');
  const { run, busy } = useAction();
  const [pw] = Form.useForm();
  const [pf] = Form.useForm();
  const s = st.data?.stats || {};
  const c = status.data;
  const shrink = (f: File) => new Promise<string>((res) => {
    const img = new Image();
    img.onload = () => {
      const k = Math.min(1, 256 / Math.max(img.width, img.height));
      const cv = document.createElement('canvas'); cv.width = img.width * k; cv.height = img.height * k;
      cv.getContext('2d')!.drawImage(img, 0, 0, cv.width, cv.height); res(cv.toDataURL('image/jpeg', 0.85));
    };
    img.src = URL.createObjectURL(f);
  });
  return (
    <>
      <PageTitle title={me?.full_name || t('حسابي')} sub={`${ROLE[me?.role || ''] || ''} · ${me?.email || ''}`}
        extra={<Select value={days} onChange={setDays} style={{ width: 130 }}
          options={[{ value: 7, label: t('آخر أسبوع') }, { value: 30, label: t('آخر شهر') }, { value: 90, label: t('آخر ٣ شهور') }]} />} />
      <Kpis loading={st.loading} items={[[t('رسايل'), s.messages_sent ?? 0], [t('مكالمات'), s.calls_made ?? 0], [t('اجتماعات'), s.meetings_booked ?? 0], [t('صفقات'), s.deals_closed ?? 0]]} />
      <MyRefLinks />
      <Card size="small" style={{ marginBottom: 16 }}>
        <Space wrap><b>{t('إشعارات على الجهاز ده')}</b>
          <Button loading={busy} onClick={() => run(async () => {
            const r = await enablePush();
            if (r !== 'ok') throw new Error(r === 'no-key' ? t('الإشعارات مش متفعّلة على السيرفر لسه') : r === 'denied' ? t('المتصفح رفض الإشعارات — فعّلها من إعدادات المتصفح') : t('المتصفح ده مابيدعمش الإشعارات'));
          }, t('الإشعارات اتفعّلت ✅'))}>{t('فعّل')}</Button>
        </Space>
      </Card>
      {c && !c.complete && <Card size="small" style={{ marginBottom: 16 }}><b>{t(t('ملفك مكتمل {0}/{1}'), c.filled, c.total)}</b> {t(t('— كمّل بياناتك من تبويب «ملفي»'))}</Card>}
      <Card>
        <Tabs items={[
          {
            key: 'p', label: t('بياناتي'), children: (
              <Form form={pf} layout="vertical" style={{ maxWidth: 520 }} initialValues={me || {}}
                onFinish={(v) => run(() => api('/api/me/profile', { method: 'PATCH', body: v }), t('اتحفظ ✅'), reload)}>
                <Space style={{ marginBottom: 16 }}>
                  <Avatar size={64} src={pf.getFieldValue('avatar') || me?.avatar_url} style={{ background: me?.avatar_color }}>{me?.full_name?.[0]}</Avatar>
                  <Upload showUploadList={false} accept="image/*" beforeUpload={(f) => { shrink(f).then((d) => { pf.setFieldValue('avatar', d); pf.submit(); }); return false; }}>
                    <Button>{t('غيّر الصورة')}</Button>
                  </Upload>
                </Space>
                <Form.Item name="avatar" hidden><Input /></Form.Item>
                <Form.Item name="full_name" label={t('الاسم')} rules={[{ required: true }]}><Input /></Form.Item>
                <Form.Item name="job_title" label={t('المسمى الوظيفي')}><Input /></Form.Item>
                <Form.Item name="phone" label={t('الموبايل')}><Input dir="ltr" /></Form.Item>
                <Form.Item name="whatsapp" label={t('واتساب')}><Input dir="ltr" /></Form.Item>
                <Form.Item name="work_email" label={t('إيميل الشغل')}><Input dir="ltr" /></Form.Item>
                <Button type="primary" htmlType="submit" loading={busy}>{t('حفظ')}</Button>
              </Form>
            ),
          },
          { key: 'q', label: t('مهماتي'), children: <Quests /> },
          { key: 'r', label: t('ملفي'), children: me ? <PersonalRecord type="employee" id={me.id} /> : null },
          {
            key: 's', label: t('مرتبي'), children: (
              <>
                <Descriptions column={1} bordered size="small" style={{ maxWidth: 520 }}>
                  <Descriptions.Item label={t('الراتب الأساسي')}>{salary.data?.basic_salary != null ? t('{0} د.إ', salary.data.basic_salary) : '—'}</Descriptions.Item>
                  <Descriptions.Item label={t('الشهر ده')}>{salary.data?.paid_this_month ? <Tag color="green">{t('اتدفع')}</Tag> : <Tag>{t('لسه')}</Tag>}</Descriptions.Item>
                </Descriptions>
                <Table size="small" style={{ marginTop: 12 }} rowKey="id" dataSource={salary.data?.payments || []} pagination={false}
                  columns={[{ title: t('التاريخ'), dataIndex: 'expense_date' }, { title: t('المبلغ'), dataIndex: 'amount' }, { title: t('البيان'), dataIndex: 'label' }]} />
              </>
            ),
          },
          {
            key: 'w', label: t('الباسورد'), children: (
              <Form form={pw} layout="vertical" style={{ maxWidth: 420 }} onFinish={(v) => run(() => api('/api/auth/password/update', { method: 'POST', body: v }), t('الباسورد اتغيّر ✅'), () => pw.resetFields())}>
                <Form.Item name="new_password" label={t('الباسورد الجديد')} rules={[{ required: true, min: 8, message: t('٨ حروف على الأقل') }]}><Input.Password dir="ltr" /></Form.Item>
                <Button type="primary" htmlType="submit" loading={busy}>{t('غيّر')}</Button>
              </Form>
            ),
          },
        ]} />
      </Card>
    </>
  );
}
