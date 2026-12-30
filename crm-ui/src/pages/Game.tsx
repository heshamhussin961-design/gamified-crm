import { isEn, t } from '../i18n';
import { useEffect, useRef, useState } from 'react';
import {
  Avatar, Badge, Button, Card, Col, DatePicker, Empty, Form, Grid, Input, InputNumber, List, Popconfirm, Row, Select, Space, Statistic, Tag, Typography,
} from 'antd';
import { ArrowLeftOutlined, ArrowRightOutlined, CheckOutlined, DeleteOutlined, GlobalOutlined, PlusOutlined, SendOutlined } from '@ant-design/icons';
import dayjs from 'dayjs';
import { api } from '../api';
import { dateText, ago, Err, PageTitle, POLL, useAction, useApi } from '../hooks';
import { isManager, roleAllows, useMe } from '../me';
import { useSearchParams } from 'react-router';
import { ROLE } from '../labels';

const PH: Record<string, string> = { happy_hour: t('🔥 ساعة سعيدة (نقاط ×2)'), lightning_round: t('⚡ جولة سريعة (×1.5)'), sniper_mode: t('🎯 وضع القنّاص (شارات)') };

/** اللعبة: المهمات، الساعات الذهبية، الليدز الساخنة، زيارة المدير، المواسم، وملخص اليوم. */
export function GamePage() {
  const { me } = useMe();
  const ph = useApi<any>('/api/power-hours/active', [], { poll: POLL });
  const hot = useApi<any>('/api/hot-leads/active', [], { poll: POLL });
  const ceo = useApi<any>('/api/ceo-visit/active', [], { poll: POLL });
  const hl = useApi<any>('/api/daily-highlights/latest');
  const seasons = useApi<any>('/api/seasons');
  const { run, busy } = useAction();
  const [phType, setPhType] = useState('happy_hour');
  const [phDur, setPhDur] = useState(60);
  const h = hl.data?.highlights;
  return (
    <>
      <PageTitle title={t('اللعبة')} sub={t('النقاط والمستويات والتحديات اللي بتخلّي الفريق يستخدم السيستم')} extra={<Space wrap>
        <Button icon={<GlobalOutlined />} href="/world" target="_blank">{t('العالم ثلاثي الأبعاد')}</Button>
        <Button href="/map" target="_blank">{t('خريطة الرحلة')}</Button>
        <Button href="/skills" target="_blank">{t('شجرة المهارات')}</Button>
      </Space>} />
      <Row gutter={[16, 16]}>
        <Col xs={24} md={8}>
          <Card title={t('⚡ الساعة الذهبية')}>
            {ph.data?.power_hour ? (
              <><Tag color="gold">{PH[ph.data.power_hour.type] || ph.data.power_hour.type}</Tag>
                <div style={{ marginTop: 8 }}>{t(t('بتخلص {0}'), ago(ph.data.power_hour.ends_at))}</div></>
            ) : <Typography.Text type="secondary">{t('مفيش ساعة ذهبية دلوقتي')}</Typography.Text>}
            {isManager(me) && !ph.data?.power_hour && (
              <Space direction="vertical" style={{ width: '100%', marginTop: 12 }}>
                <Select value={phType} onChange={setPhType} options={Object.entries(PH).map(([value, label]) => ({ value, label }))} />
                <Space.Compact style={{ width: '100%' }}><InputNumber value={phDur} onChange={(v) => setPhDur(v || 60)} min={5} max={480} style={{ width: '100%' }} /><Button disabled>{t('دقيقة')}</Button></Space.Compact>
                <Button type="primary" block loading={busy} onClick={() => run(() => api('/api/power-hours/activate', { method: 'POST', body: { type: phType, duration: phDur } }), t('اشتغلت ⚡'), ph.reload)}>{t('شغّل')}</Button>
              </Space>
            )}
          </Card>
        </Col>
        <Col xs={24} md={8}>
          <Card title={t('🔥 ليد ساخن للي يلحق')}>
            {(hot.data?.events || []).length ? (hot.data.events as any[]).map((e) => <div key={e.id}>{t(t('{0} نقطة · بيخلص {1}'), e.xp_reward, ago(e.expires_at))}</div>)
              : <Typography.Text type="secondary">{t('مفيش دلوقتي')}</Typography.Text>}
            {isManager(me) && <Button block style={{ marginTop: 12 }} loading={busy}
              onClick={() => run(() => api('/api/hot-leads/spawn', { method: 'POST', body: { xp_reward: 50, duration_secs: 300 } }), t('الليد الساخن نزل 🔥'), hot.reload)}>{t('نزّل ليد ساخن (٥٠ نقطة، ٥ دقايق)')}</Button>}
          </Card>
        </Col>
        <Col xs={24} md={8}>
          <Card title={t('👔 زيارة المدير')}>
            {ceo.data?.visit ? <Tag color="purple">{t('المدير بيلف دلوقتي — النقاط مضاعفة')}</Tag> : <Typography.Text type="secondary">{t('مفيش زيارة دلوقتي')}</Typography.Text>}
            {isManager(me) && !ceo.data?.visit && <Button block style={{ marginTop: 12 }} loading={busy}
              onClick={() => run(() => api('/api/ceo-visit/start', { method: 'POST', body: { duration: 30 } }), t('الزيارة بدأت'), ceo.reload)}>{t('ابدأ زيارة (٣٠ دقيقة)')}</Button>}
          </Card>
        </Col>
        <Col xs={24} lg={12}>
          <Card title={t('🏆 ملخص اليوم')} extra={isManager(me) && <Button size="small" loading={busy} onClick={() => run(() => api('/api/daily-highlights/generate', { method: 'POST' }), t('اتعمل ✅'), hl.reload)}>{t('اعمل ملخص النهارده')}</Button>}>
            {!h ? <Empty description={t('لسه مفيش ملخص')} image={Empty.PRESENTED_IMAGE_SIMPLE} /> : (
              <Row gutter={12}>
                {[[t('أحسن صفقة'), h.best_dealer], [t('أكتر مكالمات'), h.most_calls], [t('أكتر تحسّن'), h.most_improved], [t('نجم اليوم'), h.mvp]].map(([t, v]: any) => (
                  <Col span={12} key={t}><Statistic title={t} value={v?.full_name || v?.name || '—'} valueStyle={{ fontSize: 16 }} /></Col>
                ))}
              </Row>
            )}
          </Card>
        </Col>
        <Col xs={24} lg={12}>
          <Seasons list={seasons.data?.seasons || []} onDone={seasons.reload} />
        </Col>
      </Row>
    </>
  );
}

function Seasons({ list, onDone }: { list: any[]; onDone: () => void }) {
  const { me } = useMe();
  const { run, busy } = useAction();
  const [form] = Form.useForm();
  return (
    <Card title={t('📅 المواسم (منافسات بتاريخ)')}>
      <List size="small" dataSource={list} locale={{ emptyText: t('مفيش مواسم') }} renderItem={(s: any) => (
        <List.Item><List.Item.Meta title={s.name} description={t('لحد {0}', dateText(s.ends_at, 'D MMM YYYY'))} />{s.is_active && <Tag color="green">{t('شغّال')}</Tag>}</List.Item>
      )} />
      {isManager(me) && (
        <Form form={form} layout="inline" style={{ marginTop: 12, gap: 8 }}
          onFinish={(v) => run(() => api('/api/admin/seasons', { method: 'POST', body: { name: v.name, slug: v.slug, ends_at: v.ends_at.toISOString() } }), t('الموسم بدأ ✅'), () => { form.resetFields(); onDone(); })}>
          <Form.Item name="name" rules={[{ required: true }]}><Input placeholder={t('اسم الموسم')} /></Form.Item>
          <Form.Item name="slug" rules={[{ required: true, pattern: /^[a-z0-9-]+$/, message: t('إنجليزي') }]}><Input placeholder="code" dir="ltr" style={{ width: 110 }} /></Form.Item>
          <Form.Item name="ends_at" rules={[{ required: true }]}><DatePicker placeholder={t('بيخلص')} /></Form.Item>
          <Button type="primary" htmlType="submit" loading={busy} icon={<PlusOutlined />} />
        </Form>
      )}
    </Card>
  );
}

/** مهماتي: مهمات شخصية بتكسب نقاط. */
export function Quests() {
  const { data, reload, loading } = useApi<any>('/api/quests?status=active');
  const { run, busy } = useAction();
  const [title, setTitle] = useState('');
  const [due, setDue] = useState<dayjs.Dayjs | null>(null);
  return (
    <Card title={t('🎯 مهماتي')}>
      <Space.Compact style={{ width: '100%', marginBottom: 12 }}>
        <Input value={title} onChange={(e) => setTitle(e.target.value)} placeholder={t('مهمة جديدة…')} />
        <DatePicker value={due} onChange={setDue} placeholder={t('لحد إمتى')} />
        <Button type="primary" loading={busy} disabled={!title.trim()} onClick={() => run(() => api('/api/quests', { method: 'POST', body: { title: title.trim(), ...(due ? { due_at: due.toISOString() } : {}) } }), undefined, () => { setTitle(''); setDue(null); reload(); })}>{t('إضافة')}</Button>
      </Space.Compact>
      <List loading={loading} dataSource={data?.quests || []} locale={{ emptyText: t('مفيش مهمات') }} renderItem={(q: any) => (
        <List.Item actions={[
          <Button key="c" type="text" icon={<CheckOutlined />} onClick={() => run(() => api(`/api/quests/${q.id}/complete`, { method: 'POST' }), t('خلصت! +{0} نقطة 🎉', q.xp_reward || 0), reload)} />,
          <Popconfirm key="d" title={t('نمسحها؟')} okText={t('مسح')} cancelText={t('لأ')} onConfirm={() => run(() => api(`/api/quests/${q.id}`, { method: 'DELETE' }), undefined, reload)}>
            <Button type="text" danger icon={<DeleteOutlined />} />
          </Popconfirm>,
        ]}>
          <List.Item.Meta title={q.title} description={q.due_at ? t('لحد {0}', dateText(q.due_at, 'D MMM')) : undefined} />
        </List.Item>
      )} />
    </Card>
  );
}

/** آخر أحداث الفريق. */
export function FeedPage() {
  const { data, error, loading } = useApi<any>('/api/feed?limit=50', [], { poll: POLL, live: ['feed'] });
  return (
    <>
      <PageTitle title={t('آخر الأحداث')} />
      <Err error={error} />
      <Card>
        <List loading={loading && !data} dataSource={data?.events || []} locale={{ emptyText: t('لسه مفيش أحداث') }} renderItem={(e: any) => (
          // الإيموجي بييجي في الأيقونة وأول العنوان كمان — نشيله من العنوان؛ والرسالة الفاضية كانت بتسيب « · » لوحدها
          <List.Item><List.Item.Meta avatar={<span style={{ fontSize: 22 }}>{e.icon || '⚡'}</span>}
            title={e.icon && e.title?.startsWith(e.icon) ? e.title.slice(e.icon.length).trim() : e.title}
            description={[e.message, ago(e.created_at)].filter(Boolean).join(' · ')} /></List.Item>
        )} />
      </Card>
    </>
  );
}

/** شات الفريق الداخلي (رسايل بين الموظفين). */
export function ChatPage() {
  const { me } = useMe();
  if (!me?.id || !me.role || !roleAllows(me, 'chat')) return null;
  return <PeerChat key={me.id} myId={me.id} />;
}

function PeerChat({ myId }: { myId: string }) {
  const [params, setParams] = useSearchParams();
  const peerId = params.get('peer');
  const convs = useApi<any>('/api/chat/conversations', [], { poll: 15000 });
  // A link selects only an active peer the server returned for this user.
  const peer = peerId && convs.data?.conversations?.find((c: any) => c.id === peerId && c.id !== myId);
  const setPeer = (next: { id: string } | null) => {
    const search = new URLSearchParams(params);
    if (next) search.set('peer', next.id); else search.delete('peer');
    setParams(search, { replace: true });
  };
  const msgs = useApi<any>(peer ? `/api/chat/messages/${encodeURIComponent(peer.id)}` : null, [], { poll: 5000 });
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const text = peer ? drafts[peer.id] || '' : '';
  const setText = (value: string) => setDrafts(old => ({ ...old, [peer.id]: value }));
  const { run, busy } = useAction();
  const box = useRef<HTMLDivElement>(null);
  // على الموبايل: القايمة أو المحادثة (زي واتساب) — كانوا فوق بعض والكتابة بتنزل تحت الشاشة
  const mobile = !Grid.useBreakpoint().md;
  const list: any[] = msgs.data?.messages || [];
  useEffect(() => { if (box.current) box.current.scrollTop = box.current.scrollHeight; }, [list.length]);
  const send = () => {
    if (!peer || !text.trim() || busy) return;
    const id = peer.id;
    return run(() => api('/api/chat/messages', {
      method: 'POST', body: { receiver_id: id, content: text.trim() },
    }), undefined, () => {
      // The user may already be composing another message during this request.
      setDrafts(current => current[id] === text ? { ...current, [id]: '' } : current);
      msgs.reload();
      convs.reload();
    });
  };
  return (
    <>
      <PageTitle title={t('شات الفريق')} />
      <Row gutter={16}>
        {!(mobile && peer) && <Col xs={24} md={8}>
          <Card styles={{ body: { padding: 8, maxHeight: '70vh', overflowY: 'auto' } }}>
            <List dataSource={convs.data?.conversations || []} renderItem={(c: any) => (
              <List.Item style={{ padding: 0 }}>
                <button type="button" aria-label={c.full_name || t('فتح المحادثة')}
                  aria-current={peer?.id === c.id ? 'true' : undefined}
                  onClick={() => setPeer(c)}
                  style={{ display: 'flex', gap: 12, alignItems: 'center', width: '100%', textAlign: 'start',
                    font: 'inherit', color: 'inherit', border: 0, cursor: 'pointer', padding: 10,
                    borderRadius: 10, background: peer?.id === c.id ? 'rgba(37,99,235,.15)' : 'transparent' }}>
                  <Badge dot color={c.is_online ? 'green' : 'gray'}>
                    <Avatar src={c.avatar_url} style={{ background: c.avatar_color }}>{c.full_name?.[0]}</Avatar>
                  </Badge>
                  <span style={{ minWidth: 0, overflowWrap: 'anywhere' }}>
                    <b>{c.full_name}</b> {c.unread ? <Badge count={c.unread} /> : null}
                    <span style={{ display: 'block', fontSize: 13 }}>
                      {c.last_message ? t('{0}{1}', c.last_from_me ? t('إنت: ') : '', c.last_message.slice(0, 40)) : ROLE[c.role] || c.role}
                    </span>
                  </span>
                </button>
              </List.Item>
            )} />
          </Card>
        </Col>}
        {!(mobile && !peer) && <Col xs={24} md={16}>
          {!peer ? <Card><Empty description={t('اختار حد تكلّمه')} /></Card> : (
            <Card title={<Space>{mobile && <Button className="peer-back" type="text" aria-label={t('رجوع')} icon={isEn ? <ArrowLeftOutlined /> : <ArrowRightOutlined />} onClick={() => setPeer(null)} />}<Avatar src={peer.avatar_url} style={{ background: peer.avatar_color }}>{peer.full_name?.[0]}</Avatar>{peer.full_name}
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>{peer.is_online ? t('أونلاين') : t('آخر ظهور {0}', ago(peer.last_seen_at))}</Typography.Text></Space>}>
              <div ref={box} role="log" aria-label={peer.full_name} aria-live="polite" style={{ height: mobile ? 'max(160px, calc(100dvh - 340px - env(safe-area-inset-bottom)))' : '55vh', overflowY: 'auto', display: 'grid', gap: 8, alignContent: 'start', marginBottom: 12 }}>
                {list.map((m) => {
                  const mine = m.sender_id === myId;
                  return (
                    <div key={m.id} style={{ display: 'flex', justifyContent: mine ? 'flex-end' : 'flex-start' }}>
                      <div className="chat-bubble" style={{ maxWidth: '75%', padding: '8px 12px', borderRadius: 12, background: mine ? '#1D4ED8' : 'var(--bubble-in)', color: mine ? '#fff' : undefined }}>
                        {m.content}
                        {m.file_url && <div><a href={m.file_url} target="_blank" rel="noreferrer">{t('📎 ملف')}</a></div>}
                        <div style={{ fontSize: 11, opacity: 0.6, marginTop: 2 }}>{dateText(m.created_at, 'h:mm a')}{mine && m.read_at ? t(' · اتقرت') : ''}</div>
                      </div>
                    </div>
                  );
                })}
              </div>
              <Space.Compact style={{ width: '100%' }}>
                <Input.TextArea aria-label={t('اكتب رسالة…')} value={text} onChange={(e) => setText(e.target.value)} autoSize={{ minRows: 1, maxRows: 4 }} placeholder={t('اكتب رسالة…')}
                  onPressEnter={(e) => { if (!e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(); } }} />
                <Button type="primary" aria-label={t('إرسال')} icon={<SendOutlined />} loading={busy} disabled={busy || !text.trim()} onClick={send} />
              </Space.Compact>
            </Card>
          )}
        </Col>}
      </Row>
    </>
  );
}
