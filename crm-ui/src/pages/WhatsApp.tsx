import { systemText, t } from '../i18n';
import { isAdmin, roleAllows, useMe } from '../me';
import { useEffect, useRef, useState } from 'react';
import {
  Alert, Button, Card, Col, Descriptions, Drawer, Empty, Image, Input, List, Modal, Popconfirm, Row, Select, Space, Switch, Table, Tabs, Tag, Typography,
} from 'antd';
import { DeleteOutlined, LogoutOutlined, PlusOutlined, QrcodeOutlined, ReloadOutlined, SendOutlined } from '@ant-design/icons';
import { useNavigation } from '@refinedev/core';
import { Link } from 'react-router';
import { api } from '../api';
import { dateText, ago, dt, Err, PageTitle, POLL, useAction, useApi } from '../hooks';
import { empName, useEmployees } from './shared';

const BOT: Record<string, string> = { yusuf: t('يوسف'), khaled: t('خالد — سجل قديم'), sara: t('سارة — سجل قديم') };
const STATE: Record<string, { label: string; color: string }> = {
  active: { label: t('شغّالة'), color: 'green' }, handed_off: { label: t('اتحوّلت'), color: 'blue' },
  closed: { label: t('قفلت'), color: 'default' }, rejected: { label: t('مش عميل'), color: 'default' },
};

/** صندوق رسايل بيفتح على آخر رسالة، وبينزل لتحت لما رسالة جديدة توصل.
 * `inDrawer`: الـDrawer نفسه هو اللي بيسكرول، مش الصندوق. */
function ChatBox({ style, last, inDrawer, children }: { style: React.CSSProperties; last: unknown; inDrawer?: boolean; children: React.ReactNode }) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = inDrawer ? box.current?.closest<HTMLElement>('.ant-drawer-body') : box.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [last, inDrawer]);
  return <div ref={box} style={style}>{children}</div>;
}

/** محادثات يوسف مع العملاء على واتساب. */
export function BotChatsPage() {
  const emps = useEmployees();
  const { show } = useNavigation();
  const { data, error, loading, reload } = useApi<any>('/api/admin/bot/conversations', [], { poll: POLL });
  const { run } = useAction();
  const [open, setOpen] = useState<any | null>(null);
  const [sel, setSel] = useState<React.Key[]>([]);
  const msgs = useApi<any>(open ? `/api/admin/bot/conversations/${open.id}/messages` : null);
  return (
    <>
      <PageTitle title={t('محادثات البوتات')} sub={t('كل محادثة البوت ردّ فيها على عميل على الواتساب')} extra={!!sel.length && (
        <Popconfirm title={t('نمسح {0} محادثة؟', sel.length)} okText={t('مسح')} cancelText={t('لأ')}
          onConfirm={() => run(() => api('/api/admin/bot/conversations/delete-multiple', { method: 'POST', body: { ids: sel } }), t('اتمسحوا'), () => { setSel([]); reload(); })}>
          <Button danger icon={<DeleteOutlined />}>{t(t('مسح المحدد ({0})'), sel.length)}</Button>
        </Popconfirm>
      )} />
      <Err error={error} />
      <Table rowKey="id" loading={loading && !data} dataSource={data?.conversations || []} scroll={{ x: 800 }}
        rowSelection={{ selectedRowKeys: sel, onChange: setSel }}
        onRow={(r: any) => ({ onClick: () => setOpen(r), style: { cursor: 'pointer' } })}
        columns={[
          { title: t('العميل'), render: (_, r: any) => r.customer_name || r.customer_data?.name || '—' },
          { title: t('الرقم'), dataIndex: 'whatsapp_number', render: (v) => <span dir="ltr">+{v}</span> },
          { title: t('الحالة'), dataIndex: 'state', render: (v) => <Tag color={STATE[v]?.color}>{STATE[v]?.label || v}</Tag> },
          { title: t('اتحوّل لـ'), dataIndex: 'handed_off_to', render: (v) => (v ? empName(emps, v) : '—') },
          { title: t('آخر رسالة'), dataIndex: 'last_message_at', render: ago },
        ]} />
      <Drawer open={!!open} onClose={() => setOpen(null)} width={560}
        title={open ? <>{open.customer_name || open.customer_data?.name || t('عميل')} · <span dir="ltr">+{open.whatsapp_number}</span></> : ''}
        extra={open && <Space>
          <Popconfirm title={t('نبدأ المحادثة من الأول؟')} description={t('البوت هينسى اللي اتقال')} okText={t('أيوه')} cancelText={t('لأ')}
            onConfirm={() => run(() => api(`/api/admin/bot/conversations/${open.id}/reset`, { method: 'POST' }), t('اتصفّرت'), () => { setOpen(null); reload(); })}>
            <Button icon={<ReloadOutlined />}>{t('تصفير')}</Button>
          </Popconfirm>
          <Popconfirm title={t('نمسح المحادثة؟')} okText={t('مسح')} cancelText={t('لأ')}
            onConfirm={() => run(() => api(`/api/admin/bot/conversations/${open.id}`, { method: 'DELETE' }), t('اتمسحت'), () => { setOpen(null); reload(); })}>
            <Button danger icon={<DeleteOutlined />} />
          </Popconfirm>
        </Space>}>
        {open?.handoff_summary && <Alert type="info" message={open.handoff_summary} style={{ marginBottom: 12 }} />}
        {!msgs.loading && !(msgs.data?.messages || []).length ? <Empty description={t('مفيش رسايل محفوظة')} /> : (
          <ChatBox inDrawer style={{ display: 'grid', gap: 8 }} last={`${open?.id}:${(msgs.data?.messages || []).length}`}>
            {(msgs.data?.messages || []).map((m: any, i: number) => {
              const bot = m.role !== 'user';
              return (
                <div key={i} style={{ display: 'flex', justifyContent: bot ? 'flex-end' : 'flex-start' }}>
                  <div className="chat-bubble" style={{ maxWidth: '80%', padding: '8px 12px', borderRadius: 12, background: bot ? '#1D4ED8' : 'var(--bubble-in)', color: bot ? '#fff' : undefined }}>
                    <div style={{ fontSize: 11, opacity: 0.7, marginBottom: 2 }}>{bot ? t('🤖 {0}', BOT[m.bot_name] || t('يوسف')) : t('👤 العميل')}</div>
                    {m.content}
                    <div style={{ fontSize: 11, opacity: 0.6, marginTop: 4 }}>{dt(m.created_at)}</div>
                  </div>
                </div>
              );
            })}
          </ChatBox>
        )}
        {open && <Button block style={{ marginTop: 16 }} onClick={() => api<any>(`/api/leads?search=${open.whatsapp_number}&per_page=1`)
          .then((r) => (r.leads?.[0] ? show('leads', r.leads[0].id) : null))}>{t('افتح الليد')}</Button>}
      </Drawer>
    </>
  );
}

/** واتساب: الرقم الرسمي + أرقام QR (ربط، مسح QR، صندوق الرسايل). */
export function WhatsAppPage() {
  return (
    <>
      <PageTitle title={t('واتساب والبوت')} sub={t('قنوات الصائب ومحادثات يوسف مع العملاء')} extra={<Link to="/agent"><Button>{t('إيجنتات الصائب')}</Button></Link>} />
      <Card><Tabs items={[
        { key: 'official', label: t('الرقم الرسمي'), children: <Official /> },
        { key: 'bots', label: t('محادثات يوسف والبوتات'), children: <BotChatsPage /> },
        { key: 'qr', label: t('أرقام QR'), children: <QrAccounts /> },
        { key: 'inbox', label: t('صندوق رسايل QR'), children: <QrInbox /> },
      ]} /></Card>
    </>
  );
}

function Official() {
  const state = useApi<any>('/api/wa/channel-status', [], { poll: 30000 });
  const official = state.data?.official;
  return (
    <>
      <Err error={state.error} />
      <Alert showIcon type={official?.state === 'ready' ? 'success' : 'warning'} message={systemText(official?.message) || t('بنراجع حالة ربط الواتساب…')} style={{ marginBottom: 12 }} />
      <Descriptions column={1} bordered size="small">
        <Descriptions.Item label={t('واتساب Business الرسمي')}>{official?.verified_name || t('لم يتم التحقق من اسم الرقم')}</Descriptions.Item>
        <Descriptions.Item label={t('ردود يوسف')}>{state.data ? (state.data.bot_enabled ? t('مفعّلة للرسائل الواردة عند اكتمال اتصال الرقم') : t('متوقفة من إعدادات الشركة')) : '—'}</Descriptions.Item>
        <Descriptions.Item label={t('أرقام QR')}>{state.data ? t('{0} رقم متوصّل', state.data.qr_connected) : '—'}</Descriptions.Item>
      </Descriptions>
      {!!official?.missing?.length && <Typography.Paragraph style={{ marginTop: 12 }}>{t('المطلوب لإكمال الربط: {0}', official.missing.map(systemText).join(t("، ")))}</Typography.Paragraph>}
      <Space wrap style={{ marginTop: 12 }}><Button icon={<ReloadOutlined />} loading={state.loading} onClick={state.reload}>{t('تحديث الحالة')}</Button><Link to="/bot-chats"><Button>{t('فتح محادثات البوتات')}</Button></Link></Space>
      <Typography.Paragraph type="secondary" style={{ marginTop: 12 }}>{t('إعدادات الرقم نفسه (الاسم، الصورة، القوالب) من Meta Business Manager.')}</Typography.Paragraph>
    </>
  );
}

function QrAccounts() {
  const { data, error, loading, reload } = useApi<any>('/api/wa/accounts', [], { poll: 15000 });
  const emps = useEmployees();
  const { run, busy } = useAction();
  const [qrFor, setQrFor] = useState<string | null>(null);
  const list: any[] = data?.accounts || [];
  return (
    <>
      <Err error={error} />
      <Button type="primary" icon={<PlusOutlined />} style={{ marginBottom: 12 }} loading={busy} onClick={() => {
        let label = '';
        Modal.confirm({
          title: t('ربط رقم واتساب جديد بـQR'), content: <Input placeholder={t('اسم للرقم (مثلاً: موبايل المبيعات)')} onChange={(e) => { label = e.target.value; }} />,
          okText: t('اعمل QR'), cancelText: t('إلغاء'),
          onOk: () => run(async () => { const r = await api<any>('/api/wa/accounts', { method: 'POST', body: { label } }); reload(); setQrFor(r.id || r.account?.id); }),
        });
      }}>{t('ربط رقم جديد')}</Button>
      <Table rowKey="id" loading={loading && !data} dataSource={list} pagination={false} scroll={{ x: 800 }}
        locale={{ emptyText: t('مفيش أرقام QR متوصّلة') }}
        columns={[
          { title: t('الرقم'), render: (_, r: any) => <><b>{r.label || '—'}</b><div dir="ltr" style={{ opacity: 0.6 }}>{r.phone || ''}</div></> },
          { title: t('الحالة'), dataIndex: 'status', render: (v) => <Tag color={v === 'connected' ? 'green' : v === 'qr' ? 'gold' : 'default'}>{v === 'connected' ? t('متوصّل') : v === 'qr' ? t('مستني QR') : v}</Tag> },
          {
            title: t('صاحبه'), render: (_, r: any) => <Select size="small" aria-label={t('مسؤول الرقم {0}', r.label || r.phone || '')} allowClear style={{ width: 140 }} value={r.owner_employee_id || r.employee_id || undefined}
              options={emps.map((e) => ({ value: e.id, label: e.full_name }))}
              onChange={(employee_id) => run(() => api(`/api/wa/accounts/${r.id}/owner`, { method: 'PUT', body: { employee_id: employee_id || null } }), t('اتحدّث'), reload)} />,
          },
          { title: t('البوت'), render: (_, r: any) => <Switch size="small" aria-label={t('البوت للرقم {0}', r.label || r.phone || '')} checked={!!r.bot_enabled} onChange={(enabled) => run(() => api(`/api/wa/accounts/${r.id}/bot`, { method: 'POST', body: { enabled } }), undefined, reload)} /> },
          { title: t('آخر نشاط'), dataIndex: 'last_seen', render: ago },
          {
            title: '', render: (_, r: any) => <Space size={0}>
              {r.status !== 'connected' && <Button size="small" type="text" icon={<QrcodeOutlined />} onClick={() => setQrFor(r.id)} title={t(t('امسح QR'))} />}
              <Button size="small" type="text" icon={<ReloadOutlined />} title={t('إعادة اتصال')} onClick={() => run(() => api(`/api/wa/accounts/${r.id}/reconnect`, { method: 'POST' }), t('بيعيد الاتصال'), reload)} />
              <Popconfirm title={t('نفصل الرقم؟')} okText={t('فصل')} cancelText={t('لأ')} onConfirm={() => run(() => api(`/api/wa/accounts/${r.id}/logout`, { method: 'POST' }), t('اتفصل'), reload)}>
                <Button size="small" type="text" aria-label={t('فصل الرقم {0}', r.label || r.phone || '')} icon={<LogoutOutlined />} />
              </Popconfirm>
              <Popconfirm title={t('نمسح الرقم من السيستم؟')} okText={t('مسح')} cancelText={t('لأ')} onConfirm={() => run(() => api(`/api/wa/accounts/${r.id}`, { method: 'DELETE' }), t('اتمسح'), reload)}>
                <Button size="small" type="text" danger aria-label={t('حذف الرقم {0}', r.label || r.phone || '')} icon={<DeleteOutlined />} />
              </Popconfirm>
            </Space>,
          },
        ]} />
      <QrModal id={qrFor} onClose={() => { setQrFor(null); reload(); }} />
    </>
  );
}

function QrModal({ id, onClose }: { id: string | null; onClose: () => void }) {
  const [qr, setQr] = useState<any>(null);
  useEffect(() => {
    if (!id) { setQr(null); return; }
    let stop = false;
    const tick = async () => {
      try { const r = await api<any>(`/api/wa/accounts/${id}/qr`); if (!stop) setQr(r); } catch (e: any) { if (!stop) setQr({ error: e.message }); }
    };
    tick();
    const t = setInterval(tick, 5000);   // الـQR بيتجدد كل شوية
    return () => { stop = true; clearInterval(t); };
  }, [id]);
  return (
    <Modal open={!!id} onCancel={onClose} footer={null} title={t('امسح الكود من واتساب الموبايل')} width={360}>
      {qr?.connected || qr?.status === 'connected' ? <Alert type="success" message={t(t('الرقم اتوصّل ✅'))} /> : qr?.qr ? (
        <div style={{ textAlign: 'center' }}>
          <Image src={qr.qr} preview={false} width={240} style={{ background: '#fff', padding: 8, borderRadius: 8 }} />
          <Typography.Paragraph type="secondary" style={{ marginTop: 12 }}>{t('واتساب ← الإعدادات ← الأجهزة المرتبطة ← ربط جهاز')}</Typography.Paragraph>
        </div>
      ) : <Alert type={qr?.error || qr?.reason ? 'warning' : 'info'} message={qr?.error || (qr?.reason === 'gateway_not_configured' ? t('خدمة الـQR مش متشغّلة على السيرفر') : t('بيجهّز الكود…'))} />}
    </Modal>
  );
}

function QrInbox() {
  const convs = useApi<any>('/api/wa/conversations', [], { poll: POLL });
  const [chat, setChat] = useState<any | null>(null);
  const msgs = useApi<any>(chat ? `/api/wa/chats/${chat.id || chat.chat_id}/messages` : null, [], { poll: 15000 });
  const [text, setText] = useState('');
  const { run, busy } = useAction();
  const list: any[] = convs.data?.conversations || [];
  if (!list.length) return <Empty description={t('مفيش محادثات على أرقام QR')} />;
  return (
    <Row gutter={16}>
      <Col xs={24} md={8}>
        <List dataSource={list} renderItem={(c: any) => (
          <List.Item style={{ cursor: 'pointer', background: chat?.id === c.id ? 'rgba(37,99,235,.12)' : undefined, borderRadius: 8, padding: 10 }} onClick={() => setChat(c)}>
            <List.Item.Meta title={c.name || <span dir="ltr">{c.phone}</span>} description={<span>{c.last_message?.slice(0, 40)} · {ago(c.last_message_at)}</span>} />
          </List.Item>
        )} />
      </Col>
      <Col xs={24} md={16}>
        {!chat ? <Empty description={t('اختار محادثة')} /> : (
          <Card title={chat.name || <span dir="ltr">{chat.phone}</span>}>
            <ChatBox style={{ maxHeight: 440, overflowY: 'auto', display: 'grid', gap: 8, marginBottom: 12 }}
              last={`${chat.id || chat.chat_id}:${(msgs.data?.messages || []).length}:${(msgs.data?.messages || []).at(-1)?.id ?? ''}`}>
              {(msgs.data?.messages || []).map((m: any) => {
                const out = m.direction === 'outbound' || m.from_me;
                return (
                  <div key={m.id} style={{ display: 'flex', justifyContent: out ? 'flex-end' : 'flex-start' }}>
                    <div className="chat-bubble" style={{ maxWidth: '75%', padding: '8px 12px', borderRadius: 12, background: out ? '#15803D' : 'var(--bubble-in)', color: out ? '#fff' : undefined }}>
                      {m.body || `(${m.type})`}
                      <div style={{ fontSize: 11, opacity: 0.6 }}>{m.ts ? dateText(m.ts, 'h:mm a · D MMM') : ''}</div>
                    </div>
                  </div>
                );
              })}
            </ChatBox>
            <Space.Compact style={{ width: '100%' }}>
              <Input value={text} onChange={(e) => setText(e.target.value)} placeholder={t('اكتب رسالة…')} onPressEnter={() => text.trim() && run(() => api('/api/wa/send', {
                method: 'POST', body: { account_id: chat.account_id, to: chat.phone || chat.chat_jid, text },
              }), undefined, () => { setText(''); msgs.reload(); })} />
              <Button type="primary" icon={<SendOutlined />} loading={busy} disabled={!text.trim()} onClick={() => run(() => api('/api/wa/send', {
                method: 'POST', body: { account_id: chat.account_id, to: chat.phone || chat.chat_jid, text },
              }), undefined, () => { setText(''); msgs.reload(); })} />
            </Space.Compact>
          </Card>
        )}
      </Col>
    </Row>
  );
}

const JOB_STATUS: Record<string, { label: string; color: string }> = {
  pending: { label: t('جديد'), color: 'blue' }, screening: { label: t('بيتراجع'), color: 'gold' }, qualified: { label: t('مناسب'), color: 'green' },
  rejected: { label: t('مرفوض'), color: 'red' }, hired: { label: t('اتعيّن'), color: 'purple' }, archived: { label: t('مؤرشف'), color: 'default' },
};

/** طلبات التوظيف اللي جت على الواتساب. */
export function JobAppsPage() {
  const { data, error, loading, reload } = useApi<any>('/api/admin/job-applications');
  const { run } = useAction();
  const [sel, setSel] = useState<React.Key[]>([]);
  const [open, setOpen] = useState<any | null>(null);
  return (
    <>
      <PageTitle title={t('طلبات التوظيف')} sub={t('اللي بعتوا يطلبوا شغل على واتساب الشركة')} extra={!!sel.length && (
        <Popconfirm title={t('نمسح {0} طلب؟', sel.length)} okText={t('مسح')} cancelText={t('لأ')}
          onConfirm={() => run(() => api('/api/admin/job-applications/delete-multiple', { method: 'POST', body: { ids: sel } }), t('اتمسحوا'), () => { setSel([]); reload(); })}>
          <Button danger icon={<DeleteOutlined />}>{t('مسح المحدد')}</Button>
        </Popconfirm>
      )} />
      <Err error={error} />
      <Table rowKey="id" loading={loading} dataSource={data?.applications || []} rowSelection={{ selectedRowKeys: sel, onChange: setSel }} scroll={{ x: 800 }}
        onRow={(r: any) => ({ onClick: (e) => { if (!(e.target as HTMLElement).closest('.ant-select,button,.ant-checkbox')) setOpen(r); }, style: { cursor: 'pointer' } })}
        columns={[
          { title: t('الاسم'), dataIndex: 'applicant_name' },
          { title: t('الرقم'), dataIndex: 'whatsapp_number', render: (v) => <span dir="ltr">+{v}</span> },
          { title: t('الخبرة'), dataIndex: 'experience_years', render: (v) => (v != null ? t('{0} سنين', v) : '—') },
          { title: t('التقييم'), dataIndex: 'ai_score', render: (v) => v ?? '—' },
          {
            title: t('الحالة'), dataIndex: 'status', render: (v, r: any) => <Select size="small" value={v} style={{ width: 120 }}
              options={Object.entries(JOB_STATUS).map(([value, s]) => ({ value, label: s.label }))}
              onChange={(status) => run(() => api(`/api/admin/job-applications/${r.id}/status`, { method: 'PATCH', body: { status } }), t('اتحدّثت'), reload)} />,
          },
          { title: t('وصل'), dataIndex: 'created_at', render: ago },
        ]} />
      <Drawer open={!!open} onClose={() => setOpen(null)} title={open?.applicant_name} width={480}>
        {open && <Descriptions column={1} bordered size="small">
          <Descriptions.Item label={t('الرقم')}><span dir="ltr">+{open.whatsapp_number}</span></Descriptions.Item>
          <Descriptions.Item label={t('المهارات')}>{open.skills || '—'}</Descriptions.Item>
          <Descriptions.Item label={t('الراتب المتوقع')}>{open.expected_salary || '—'}</Descriptions.Item>
          <Descriptions.Item label={t('متاح إمتى')}>{open.availability || '—'}</Descriptions.Item>
          <Descriptions.Item label={t('تقييم الذكاء')}>{open.ai_evaluation || '—'}</Descriptions.Item>
        </Descriptions>}
        {open && <Button block style={{ marginTop: 16 }} href={`https://wa.me/${open.whatsapp_number}`} target="_blank">{t('كلّمه على واتساب')}</Button>}
      </Drawer>
    </>
  );
}

/** الربط مع خدمات تانية: حالة كل ربط وإزاي يتظبط. */
export function IntegrationsPage() {
  const { me } = useMe();
  const marketing = roleAllows(me, 'ads');
  const meta = useApi<any>(marketing ? '/api/admin/ads/live-summary' : null);
  const hooks = useApi<any>(isAdmin(me) ? '/api/webhooks' : null);
  const wa = useApi<any>('/api/wa/accounts');
  const items = [
    ...(marketing ? [{ name: t('إعلانات ميتا (فيسبوك وإنستجرام)'), ok: meta.data?.ok && meta.data?.configured !== false, desc: t('الأرقام، وتشغيل وإيقاف الحملات، وليدز الفورم بتدخل لوحدها.') }] : []),
    { name: t('واتساب QR'), ok: (wa.data?.accounts || []).some((a: any) => a.status === 'connected'), desc: t('أرقام الموظفين المربوطة بالـQR — الرسايل بتتسجّل على الليدز.') },
    { name: 'Property Finder', ok: null, desc: t('المشاريع والعقارات بتتزامن يوميًا من Property Finder على السيرفر.') },
    ...(isAdmin(me) ? [{ name: t('Zapier / n8n / أي نظام'), ok: (hooks.data?.webhooks || []).length > 0, desc: t('من الإعدادات ← وصلات الربط: السيستم يبعت الأحداث لأي رابط.') }] : []),
  ];
  return (
    <>
      <PageTitle title={t('المنصّات')} sub={t('الخدمات المتوصّلة بالسيستم')} />
      <Row gutter={[16, 16]}>
        {items.map((i) => (
          <Col xs={24} md={12} xl={8} key={i.name}>
            <Card title={i.name} extra={i.ok === null ? null : <Tag color={i.ok ? 'green' : 'default'}>{i.ok ? t('متوصّل') : t('مش متوصّل')}</Tag>} style={{ height: '100%' }}>
              <Typography.Paragraph style={{ margin: 0 }}>{i.desc}</Typography.Paragraph>
            </Card>
          </Col>
        ))}
      </Row>
    </>
  );
}
