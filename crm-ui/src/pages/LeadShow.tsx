import { t } from '../i18n';
import { useEffect, useRef, useState } from 'react';
import { useInvalidate, useNavigation, useParsed } from '@refinedev/core';
import {
  Alert, App, Avatar, Button, Card, Col, DatePicker, Descriptions, Dropdown, Empty, Form, Input, InputNumber, Modal, Popconfirm, Progress,
  Row, Select, Skeleton, Space, Tabs, Tag, Timeline, Tooltip, Typography,
} from 'antd';
import {
  ArrowRightOutlined, BulbOutlined, CalendarOutlined, CheckCircleOutlined, DeleteOutlined, EditOutlined, InboxOutlined, MoreOutlined,
  PhoneOutlined, PushpinFilled, PushpinOutlined, ShareAltOutlined, WhatsAppOutlined,
} from '@ant-design/icons';
import { api, SOURCE, STATUS } from '../api';
import { dateText, ago, dt, money, useAction, useApi } from '../hooks';
import { isManager, useMe } from '../me';
import { Documents, PersonalRecord } from '../components/Records';
import { leadPriority } from './LeadsList';
import { PROPERTY_TYPE } from '../labels';
import { empName, useEmployees } from './shared';

const ACTION_LABEL: Record<string, string> = {
  note_added: t('ملاحظة'), call: t('مكالمة'), call_made: t('مكالمة'), whatsapp_sent: t('رسالة واتساب'), whatsapp_received: t('العميل ردّ'),
  status_change: t('تغيير حالة'), deal_closed: t('صفقة'), meeting_booked: t('اجتماع'), lead_claimed: t('استلام'), lead_transferred: t('تحويل'),
};

function messageState(m: {direction?: string; wa_status?: string}) {
  if (m.direction === 'inbound') return {title: t('العميل بعت'), color: 'green'};
  switch (m.wa_status) {
    case 'read': return {title: t('العميل قرأ الرسالة'), color: 'green'};
    case 'delivered': return {title: t('تم التسليم'), color: 'green'};
    case 'sent': return {title: t('اتبعت للعميل'), color: 'blue'};
    case 'failed': return {title: t('فشل الإرسال'), color: 'red'};
    case 'skipped': return {title: t('لم تُرسل'), color: 'orange'};
    default: return {title: t('الإرسال غير مؤكد'), color: 'orange'};
  }
}

// الصفحة بتفضل مركّبة لما تنقل من ليد لليد (الجرس / البحث): الـkey بيعيد تركيبها
// عشان الرقم اللي اتكشف وتحليل الذكاء ومسودة الملاحظة مايفضلوش من الليد اللي قبله.
export function LeadShow() {
  const { id } = useParsed();
  return <LeadShowInner key={String(id ?? '')} id={id} />;
}

function LeadShowInner({ id }: { id?: string | number }) {
  const { me } = useMe();
  const { list: goList } = useNavigation();
  const invalidate = useInvalidate();
  // بعد المسح/الأرشفة: قايمة الليدز المتخزّنة لازم تترمي، وإلا بتفتح بالنسخة
  // القديمة والليد اللي اتمسح «بيرجع تاني» لحد التحديث الجاي.
  const list = (r: string) => { invalidate({ resource: r, invalidates: ['list', 'many'] }); goList(r); };
  const emps = useEmployees();
  const { message } = App.useApp();
  const { data, error, loading, reload } = useApi<any>(id ? `/api/leads/${id}` : null, [], { poll: 45000, live: ['leads', 'notes'] });
  const { run, busy } = useAction();
  const [note, setNote] = useState('');
  const [modal, setModal] = useState<'' | 'call' | 'deal' | 'edit' | 'follow'>('');
  const [hint, setHint] = useState<any>(null);
  const [phone, setPhone] = useState<string | null>(null);

  if (error) return <Alert type="error" message={error} showIcon />;
  if (loading && !data) return <Skeleton active />;
  if (!data) return null;
  const lead = data.lead || {};
  const notes: any[] = [...(data.notes || [])].sort((a, b) => Number(!!b.is_pinned) - Number(!!a.is_pinned));
  const msgs: any[] = data.messages || [];
  const acts: any[] = data.actions || [];
  const prio = leadPriority(lead);
  const shownPhone = phone || lead.phone;
  const masked = /[*•x]/i.test(String(lead.phone || ''));

  // التايم لاين: كل حاجة حصلت مع العميل بالترتيب
  const timeline = [
    ...notes.map((n) => ({ at: n.created_at, color: 'gold', icon: n.is_pinned ? '📌' : '📝', title: t('ملاحظة — {0}', n.employees?.full_name || ''), body: n.note_text })),
    ...msgs.map((m) => ({ at: m.created_at, ...messageState(m), icon: '💬', body: m.message_text || t('({0})', m.message_type || t('رسالة')) })),
    ...acts.filter((a) => a.action !== 'note_added').map((a) => ({
      at: a.created_at, color: 'purple', icon: '⚡', title: `${ACTION_LABEL[a.action] || a.action} — ${empName(emps, a.employee_id)}`,
      body: [a.details?.outcome_label, a.details?.to_status && STATUS[a.details.to_status]?.label, a.details?.notes].filter(Boolean).join(' · '),
    })),
    { at: lead.created_at, color: 'gray', icon: '✨', title: t('الليد اتسجّل من {0}', SOURCE[lead.source] || lead.source || '—'), body: '' },
  ].filter((x) => x.at).sort((a, b) => String(b.at).localeCompare(String(a.at)));

  const moreItems = [
    { key: 'edit', icon: <EditOutlined />, label: t('تعديل البيانات'), onClick: () => setModal('edit') },
    { key: 'share', icon: <ShareAltOutlined />, label: t('شارك مع شريكي'), onClick: () => run(() => api('/api/partnerships/share-lead', { method: 'POST', body: { lead_id: lead.id } }), t('اتشارك ✅')) },
    {
      key: 'arch', icon: <InboxOutlined />, label: t('أرشفة'), onClick: () => Modal.confirm({
        title: t('نأرشف الليد ده؟'), okText: t('أرشفة'), cancelText: t('لأ'),
        onOk: () => run(async () => { await api(`/api/admin/leads/${lead.id}/archive`, { method: 'POST' }); list('leads'); }, t('اتأرشف')),
      }),
    },
    ...(isManager(me) ? [{
      key: 'del', icon: <DeleteOutlined />, danger: true, label: t('مسح نهائي'), onClick: () => Modal.confirm({
        title: t('نمسح الليد نهائيًا؟'), okText: t('مسح'), okButtonProps: { danger: true }, cancelText: t('لأ'),
        onOk: () => run(async () => { await api(`/api/leads/${lead.id}`, { method: 'DELETE' }); list('leads'); }, t('اتمسح')),
      }),
    }] : []),
  ];

  return (
    <div style={{ display: 'grid', gap: 16 }}>
      <Card>
        <div style={{ display: 'flex', justifyContent: 'space-between', gap: 16, flexWrap: 'wrap', alignItems: 'center' }}>
          <Space size="middle">
            <Button type="text" icon={<ArrowRightOutlined />} onClick={() => list('leads')} />
            <Avatar size={52} style={{ background: prio === 'late' ? '#EF4444' : prio === 'hot' ? '#F97316' : '#2563EB', fontSize: 22 }}>{(lead.name || '?')[0]}</Avatar>
            <div>
              <Typography.Title level={3} style={{ margin: 0 }}>{lead.name || t('بدون اسم')}</Typography.Title>
              <Space wrap size={4} style={{ marginTop: 4 }}>
                <Tag color={STATUS[lead.status]?.color}>{STATUS[lead.status]?.label || lead.status}</Tag>
                {prio === 'late' && <Tag color="red">{t(t('متأخر — محدش كلّمه من يوم'))}</Tag>}
                {prio === 'hot' && <Tag color="orange">{t(t('🔥 ساخن'))}</Tag>}
                <Tag>{SOURCE[lead.source] || lead.source}</Tag>
                <Typography.Text type="secondary">{t(t('اتضاف {0}'), ago(lead.created_at))}</Typography.Text>
              </Space>
            </div>
          </Space>
          <Space wrap>
            <Button type="primary" icon={<PhoneOutlined />} onClick={() => setModal('call')}>{t('سجّل مكالمة')}</Button>
            {shownPhone && !masked && <Button icon={<WhatsAppOutlined />} href={`https://wa.me/${String(shownPhone).replace(/\D/g, '')}`} target="_blank">{t('واتساب')}</Button>}
            <Button icon={<CheckCircleOutlined />} onClick={() => setModal('deal')}>{t('قفل صفقة')}</Button>
            <Button icon={<CalendarOutlined />} onClick={() => setModal('follow')}>{t('متابعة')}</Button>
            <Dropdown menu={{ items: moreItems }}><Button icon={<MoreOutlined />} /></Dropdown>
          </Space>
        </div>
      </Card>

      <Row gutter={[16, 16]}>
        <Col xs={24} lg={8}>
          <Card title={t('البيانات')} style={{ marginBottom: 16 }}>
            <Space direction="vertical" style={{ width: '100%' }} size="middle">
              <div>
                <Typography.Text type="secondary">{t('الحالة')}</Typography.Text>
                <Select style={{ width: '100%', marginTop: 6 }} value={lead.status} disabled={busy}
                  options={Object.entries(STATUS).map(([k, s]) => ({ value: k, label: <Tag color={s.color}>{s.label}</Tag> }))}
                  onChange={(status) => run(() => api(`/api/leads/${lead.id}/status`, { method: 'PATCH', body: { status } }), t('الحالة اتغيّرت ✅'), reload)} />
              </div>
              <div>
                <Typography.Text type="secondary">{t('المسؤول')}</Typography.Text>
                <Select style={{ width: '100%', marginTop: 6 }} value={lead.assigned_to || undefined} placeholder={t('مش متوزّع')} disabled={busy}
                  showSearch optionFilterProp="label" options={emps.map((e) => ({ value: e.id, label: e.full_name }))}
                  onChange={(employee_id) => run(() => api(`/api/leads/${lead.id}/transfer`, { method: 'POST', body: { employee_id } }), t('الليد اتحوّل ✅'), reload)} />
              </div>
              <Descriptions column={1} size="small" bordered>
                <Descriptions.Item label={t('الموبايل')}>
                  <Space><span dir="ltr">{shownPhone || '—'}</span>
                    {masked && <Button size="small" onClick={() => api<any>(`/api/leads/${lead.id}/contact`).then((r) => setPhone(r.phone)).catch((e) => message.error(e.message))}>{t('إظهار')}</Button>}
                  </Space>
                </Descriptions.Item>
                <Descriptions.Item label={t('الإيميل')}>{lead.email || '—'}</Descriptions.Item>
                <Descriptions.Item label={t('الجودة')}>{({ hot: t('🔥 ساخن'), warm: t('دافي'), cold: t('بارد') } as Record<string, string>)[lead.quality] || '—'}</Descriptions.Item>
                <Descriptions.Item label={t('الميزانية')}>{lead.budget ? money(lead.budget) : '—'}</Descriptions.Item>
                <Descriptions.Item label={t('نوع العقار')}>{PROPERTY_TYPE[lead.property_type] || lead.property_type || '—'}</Descriptions.Item>
                <Descriptions.Item label={t('الغرف')}>{lead.bedrooms ?? '—'}</Descriptions.Item>
                <Descriptions.Item label={t('المنطقة المطلوبة')}>{lead.preferred_location || '—'}</Descriptions.Item>
                <Descriptions.Item label={t('المطوّر')}>{lead.developer || '—'}</Descriptions.Item>
                <Descriptions.Item label={t('الجنسية')}>{lead.nationality || '—'}</Descriptions.Item>
                <Descriptions.Item label={t('آخر تواصل')}>{ago(lead.last_contact_at)}</Descriptions.Item>
                <Descriptions.Item label={t('المتابعة الجاية')}>{lead.followup_deadline || lead.next_follow_up ? dt(lead.followup_deadline || lead.next_follow_up) : '—'}</Descriptions.Item>
                <Descriptions.Item label={t('مرات التواصل')}>{lead.contact_count ?? 0}</Descriptions.Item>
              </Descriptions>
            </Space>
          </Card>

          <Card title={<Space><BulbOutlined /> {t('تقييم الذكاء الاصطناعي')}</Space>} style={{ marginBottom: 16 }}
            extra={<Button size="small" loading={busy} onClick={() => run(async () => { setHint(await api<any>('/api/ai/hint', { method: 'POST', body: { lead_id: lead.id } })); }, undefined, reload)}>{t('حلّل دلوقتي')}</Button>}>
            {lead.lead_score != null || hint ? (
              <>
                <Progress type="dashboard" percent={hint?.lead_score ?? lead.lead_score ?? 0} size={90}
                  strokeColor={(hint?.lead_score ?? lead.lead_score) >= 75 ? '#F97316' : '#2563EB'} format={(p) => `${p}`} />
                <div className="note-text" style={{ marginTop: 8 }}>{hint?.suggestion || lead.ai_summary}</div>
                {hint?.recommended_action && <Tag color="blue" style={{ marginTop: 8 }}>{t('الخطوة الجاية:')} {({ call: t(t('اتصال')), whatsapp: t(t('واتساب')), meeting: t(t('اجتماع')), follow_up: t(t('متابعة')), close_deal: t(t('قفل صفقة')), drop: t(t('سيبه')) } as Record<string, string>)[hint.recommended_action] || hint.recommended_action}</Tag>}
              </>
            ) : <Typography.Text type="secondary">{t('لسه ماتحلّلش — دوس «حلّل دلوقتي».')}</Typography.Text>}
          </Card>

          {!!data.views?.length && (
            <Card title={t('مين فتح الليد')}>
              {data.views.map((v: any, i: number) => <div key={`${v.employee_id}-${i}`} style={{ fontSize: 13 }}>{t(t('{0} — {1} مرة · آخرها {2}'), v.name, v.times, ago(v.at))}</div>)}
            </Card>
          )}
        </Col>

        <Col xs={24} lg={16}>
          <Card>
            <Tabs className="bq-lead-tabs" items={[
              {
                key: 't', label: t('الخط الزمني ({0})', timeline.length), children: (
                  <>
                    <Space.Compact style={{ width: '100%', marginBottom: 16 }}>
                      <Input.TextArea value={note} onChange={(e) => setNote(e.target.value)} autoSize={{ minRows: 1, maxRows: 5 }} placeholder={t('اكتب ملاحظة…')} />
                      <Button type="primary" loading={busy} disabled={!note.trim()} onClick={() => run(async () => {
                        await api(`/api/leads/${lead.id}/notes`, { method: 'POST', body: { note_text: note.trim() } }); setNote('');
                      }, t('الملاحظة اتحفظت'), reload)}>{t('حفظ')}</Button>
                    </Space.Compact>
                    <Timeline items={timeline.map((ev) => ({
                      color: ev.color, children: (
                        <div>
                          <div><b>{ev.icon} {ev.title}</b> <Typography.Text type="secondary" style={{ fontSize: 12 }}>· {dt(ev.at)}</Typography.Text></div>
                          {ev.body && <div className="note-text" style={{ opacity: 0.9 }}>{ev.body}</div>}
                        </div>
                      ),
                    }))} />
                  </>
                ),
              },
              {
                key: 'n', label: t('الملاحظات ({0})', notes.length), children: notes.length ? notes.map((n) => (
                  <Card key={n.id} size="small" style={{ marginBottom: 8 }} extra={<Space size={0}>
                    <Tooltip title={n.is_pinned ? t('إلغاء التثبيت') : t('تثبيت')}>
                      <Button type="text" size="small" icon={n.is_pinned ? <PushpinFilled style={{ color: '#F59E0B' }} /> : <PushpinOutlined />}
                        onClick={() => run(() => api(`/api/notes/${n.id}`, { method: 'PATCH', body: { is_pinned: !n.is_pinned } }), undefined, reload)} />
                    </Tooltip>
                    <Popconfirm title={t('نمسح الملاحظة؟')} okText={t('مسح')} cancelText={t('لأ')} onConfirm={() => run(() => api(`/api/notes/${n.id}`, { method: 'DELETE' }), t('اتمسحت'), reload)}>
                      <Button type="text" size="small" danger icon={<DeleteOutlined />} />
                    </Popconfirm>
                  </Space>} title={<Typography.Text type="secondary" style={{ fontSize: 12, fontWeight: 400 }}>{n.employees?.full_name} · {ago(n.created_at)}</Typography.Text>}>
                    <div className="note-text">{n.note_text}</div>
                  </Card>
                )) : <Empty description={t('مفيش ملاحظات')} />,
              },
              {
                key: 'w', label: t('الواتساب ({0})', msgs.length), children: msgs.length ? (
                  <ChatBox style={{ maxHeight: 520, overflowY: 'auto', display: 'grid', gap: 8 }} last={msgs.length}>
                    {[...msgs].sort((a, b) => String(a.created_at).localeCompare(String(b.created_at))).map((m) => (
                      <div key={m.id} style={{ display: 'flex', justifyContent: m.direction === 'inbound' ? 'flex-start' : 'flex-end' }}>
                        <div className="chat-bubble" style={{ maxWidth: '75%', padding: '8px 12px', borderRadius: 12, background: m.direction === 'inbound' ? 'var(--bubble-in)' : '#1D4ED8', color: m.direction === 'inbound' ? undefined : '#fff' }}>
                          {m.message_text || t('({0})', m.message_type || t('رسالة'))}
                          <div style={{ fontSize: 12, marginTop: 4 }}>
                            {m.direction === 'outbound' && <b>{messageState(m).title} · </b>}
                            {dateText(m.created_at, 'h:mm a · D MMM')}
                          </div>
                        </div>
                      </div>
                    ))}
                  </ChatBox>
                ) : <Empty description={t('مفيش رسايل')} />,
              },
              { key: 'f', label: t('حقول إضافية'), children: <CustomValues leadId={lead.id} /> },
              { key: 'd', label: t('مستندات'), children: <Documents entityType="lead" entityId={lead.id} /> },
              { key: 'p', label: t('ملف العميل'), children: <PersonalRecord type="lead" id={lead.id} /> },
            ]} />
          </Card>
        </Col>
      </Row>

      <CallModal open={modal === 'call'} leadId={lead.id} onClose={() => setModal('')} onDone={reload} />
      <DealModal open={modal === 'deal'} leadId={lead.id} onClose={() => setModal('')} onDone={reload} />
      <FollowModal open={modal === 'follow'} leadId={lead.id} onClose={() => setModal('')} onDone={reload} />
      <EditModal open={modal === 'edit'} lead={lead} onClose={() => setModal('')} onDone={reload} />
    </div>
  );
}

/** صندوق رسايل بيفتح على آخر رسالة، وبينزل لتحت لما رسالة جديدة توصل. */
function ChatBox({ style, last, children }: { style: React.CSSProperties; last: unknown; children: React.ReactNode }) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => { if (box.current) box.current.scrollTop = box.current.scrollHeight; }, [last]);
  return <div ref={box} style={style}>{children}</div>;
}

function CallModal({ open, leadId, onClose, onDone }: { open: boolean; leadId: string; onClose: () => void; onDone: () => void }) {
  const outcomes = useApi<any>(open ? '/api/actions/call/outcomes' : null);
  const [form] = Form.useForm();
  const { run, busy } = useAction();
  return (
    <Modal title={t('تسجيل مكالمة')} open={open} onCancel={onClose} okText={t('حفظ')} cancelText={t('إلغاء')} confirmLoading={busy} destroyOnHidden
      onOk={() => form.submit()}>
      <Form form={form} layout="vertical" onFinish={(v) => run(() => api('/api/actions/call', {
        method: 'POST', body: { lead_id: leadId, outcome: v.outcome, notes: v.notes || null, follow_up_at: v.follow_up_at ? v.follow_up_at.toISOString() : null },
      }), t('اتسجّلت ✅'), () => { onDone(); onClose(); })}>
        <Form.Item name="outcome" label={t('النتيجة')} rules={[{ required: true, message: t('اختار النتيجة') }]}>
          <Select options={(outcomes.data?.outcomes || []).map((o: any) => ({ value: o.value, label: o.label }))} />
        </Form.Item>
        <Form.Item name="follow_up_at" label={t('متابعة إمتى (اختياري)')}><DatePicker showTime style={{ width: '100%' }} /></Form.Item>
        <Form.Item name="notes" label={t('ملاحظات')}><Input.TextArea autoSize={{ minRows: 2 }} /></Form.Item>
      </Form>
    </Modal>
  );
}

function DealModal({ open, leadId, onClose, onDone }: { open: boolean; leadId: string; onClose: () => void; onDone: () => void }) {
  const [form] = Form.useForm();
  const { run, busy } = useAction();
  return (
    <Modal title={t('قفل صفقة 🎉')} open={open} onCancel={onClose} okText={t('قفل الصفقة')} cancelText={t('إلغاء')} confirmLoading={busy} destroyOnHidden
      onOk={() => form.submit()}>
      <Form form={form} layout="vertical" onFinish={(v) => run(() => api('/api/actions/close-deal', { method: 'POST', body: { lead_id: leadId, ...v } }),
        t('مبروك! الصفقة اتقفلت 🎉'), () => { onDone(); onClose(); })}>
        <Form.Item name="deal_value" label={t('قيمة الصفقة (د.إ)')} rules={[{ required: true, message: t('القيمة مطلوبة') }]}><InputNumber min={0} style={{ width: '100%' }} /></Form.Item>
        <Form.Item name="notes" label={t('تفاصيل')}><Input.TextArea autoSize={{ minRows: 2 }} /></Form.Item>
      </Form>
    </Modal>
  );
}

function FollowModal({ open, leadId, onClose, onDone }: { open: boolean; leadId: string; onClose: () => void; onDone: () => void }) {
  const [days, setDays] = useState(1);
  const { run, busy } = useAction();
  return (
    <Modal title={t('موعد المتابعة')} open={open} onCancel={onClose} okText={t('حفظ')} cancelText={t('إلغاء')} confirmLoading={busy}
      onOk={() => run(() => api(`/api/leads/${leadId}/followup`, { method: 'PATCH', body: { days } }), t('اتحدد ✅'), () => { onDone(); onClose(); })}>
      <Typography.Paragraph>{t('هتفكّرك بالليد بعد:')}</Typography.Paragraph>
      <Select value={days} onChange={setDays} style={{ width: '100%' }}
        options={[1, 2, 3, 5, 7, 14, 30].map((x) => ({ value: x, label: x === 1 ? t('بكرة') : t('{0} أيام', x) }))} />
    </Modal>
  );
}

function EditModal({ open, lead, onClose, onDone }: { open: boolean; lead: any; onClose: () => void; onDone: () => void }) {
  const [form] = Form.useForm();
  const { run, busy } = useAction();
  return (
    <Modal title={t('تعديل بيانات الليد')} open={open} onCancel={onClose} okText={t('حفظ')} cancelText={t('إلغاء')} confirmLoading={busy} destroyOnHidden
      afterOpenChange={(o) => o && form.setFieldsValue(lead)}
      onOk={() => form.submit()}>
      <Form form={form} layout="vertical" onFinish={(v) => run(() => api(`/api/leads/${lead.id}`, { method: 'PATCH', body: v }), t('اتعدّل ✅'), () => { onDone(); onClose(); })}>
        <Form.Item name="name" label={t('الاسم')} rules={[{ required: true }]}><Input /></Form.Item>
        <Form.Item name="phone" label={t('الموبايل')}><Input dir="ltr" style={{ direction: 'ltr' }} /></Form.Item>
        <Form.Item name="email" label={t('الإيميل')}><Input dir="ltr" style={{ direction: 'ltr' }} /></Form.Item>
        <Row gutter={12}>
          <Col xs={24} sm={12}><Form.Item name="source" label={t('المصدر')}><Select options={Object.entries(SOURCE).map(([value, label]) => ({ value, label }))} /></Form.Item></Col>
          <Col xs={24} sm={12}><Form.Item name="quality" label={t('الجودة')}><Select allowClear options={[{ value: 'hot', label: t('🔥 ساخن') }, { value: 'warm', label: t('دافي') }, { value: 'cold', label: t('بارد') }]} /></Form.Item></Col>
        </Row>
        <Row gutter={12}>
          <Col xs={24} sm={12}><Form.Item name="budget" label={t('الميزانية (د.إ)')}><InputNumber min={0} style={{ width: '100%' }} /></Form.Item></Col>
          <Col xs={24} sm={12}><Form.Item name="property_type" label={t('نوع العقار')}><Select allowClear options={Object.entries(PROPERTY_TYPE).map(([value, label]) => ({ value, label }))} /></Form.Item></Col>
          <Col span={8}><Form.Item name="bedrooms" label={t('الغرف')}><InputNumber min={0} style={{ width: '100%' }} /></Form.Item></Col>
          <Col span={16}><Form.Item name="preferred_location" label={t('المنطقة المطلوبة')}><Input /></Form.Item></Col>
          <Col span={12}><Form.Item name="developer" label={t('المطوّر')}><Input /></Form.Item></Col>
          <Col span={12}><Form.Item name="nationality" label={t('الجنسية')}><Input /></Form.Item></Col>
        </Row>
        <Form.Item name="notes" label={t('ملاحظات عامة')}><Input.TextArea autoSize={{ minRows: 2 }} /></Form.Item>
      </Form>
    </Modal>
  );
}

/** قيم الحقول المخصصة على الليد (الحقول نفسها من الإعدادات). */
function CustomValues({ leadId }: { leadId: string }) {
  const fields = useApi<any>('/api/custom-fields?entity_type=lead');
  const vals = useApi<any>(`/api/custom-fields/values/${leadId}`);
  const { run, busy } = useAction();
  const list: any[] = fields.data?.fields || [];
  if (!list.length) return <Empty description={t('مفيش حقول إضافية — ضيفها من الإعدادات ← حقول مخصصة')} />;
  const init = Object.fromEntries((vals.data?.values || []).map((v: any) => [v.field_id, v.value]));
  return (
    <Form layout="vertical" key={JSON.stringify(init)} initialValues={init}
      onFinish={(v) => run(() => api(`/api/custom-fields/values/${leadId}`, { method: 'POST', body: { values: v } }), t('اتحفظت ✅'), vals.reload)}>
      {list.map((f) => (
        <Form.Item key={f.id} name={f.id} label={f.field_label} rules={[{ required: !!f.required }]}>
          {f.field_type === 'select' ? <Select allowClear options={(f.options || []).map((o: string) => ({ value: o, label: o }))} />
            : f.field_type === 'boolean' ? <Select allowClear options={[{ value: 'true', label: t('أيوه') }, { value: 'false', label: t('لأ') }]} />
              : <Input type={f.field_type === 'number' ? 'number' : f.field_type === 'date' ? 'date' : 'text'} />}
        </Form.Item>
      ))}
      <Button type="primary" htmlType="submit" loading={busy}>{t('حفظ')}</Button>
    </Form>
  );
}
