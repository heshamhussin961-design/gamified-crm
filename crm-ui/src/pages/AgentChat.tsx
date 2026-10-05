import { t } from '../i18n';
import { useEffect, useRef, useState } from 'react';
import { Alert, Avatar, Button, Card, Input, Space, Tag, Typography } from 'antd';
import { PaperClipOutlined, SendOutlined } from '@ant-design/icons';
import { Col, Row, Statistic, Switch, Upload } from 'antd';
import { isAdmin, isManager, useMe } from '../me';
import { api, apiStream } from '../api';
import { PageTitle, useAction, useApi } from '../hooks';

type Msg = { role: 'user' | 'assistant'; content: string; confirmations?: any[] };

// **نص** بسيط → عريض. غير كده النص بيتعرض زي ما هو (مفيش HTML).
function Rich({ text }: { text: string }) {
  return (
    <div className="chat-bubble">
      {text.split(/(\*\*[^*]+\*\*)/g).map((p, i) => (p.startsWith('**') ? <b key={i}>{p.slice(2, -2)}</b> : <span key={i}>{p}</span>))}
    </div>
  );
}

/** «برق»: مساعد الإدارة — بيسأل القاعدة ويقترح إجراءات بتتأكد قبل التنفيذ. */
export function AgentChatPage() {
  const brief = useApi<any>('/api/agent/briefing');
  const mode = useApi<any>('/api/agent/mode');
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [text, setText] = useState('');
  const { me } = useMe();
  const tel = useApi<any>(isManager(me) ? '/api/agent/telemetry?days=7' : null);
  const [img, setImg] = useState<{ b64: string; mime: string; name: string } | null>(null);
  const [phase, setPhase] = useState('');
  const { run, busy } = useAction();
  const box = useRef<HTMLDivElement>(null);
  // بنسكرول جوّه صندوق الشات بس — scrollIntoView كان بيحرّك الصفحة كلها
  useEffect(() => { if (box.current) box.current.scrollTop = box.current.scrollHeight; }, [msgs, busy]);

  const ask = (q: string) => {
    if (!q.trim()) return;
    // السيرفر بياخد آخر ٦ بس — مفيش داعي نبعت المحادثة كلها كل مرة
    const history = msgs.slice(-6).map(({ role, content }) => ({ role, content }));
    setMsgs((m) => [...m, { role: 'user', content: q }]);
    setText('');
    run(async () => {
      setPhase(t('صائب بيفكر…'));
      // الحالة بتوصل أول بأول («بقرا أرقام الليدز…») بدل ما الشاشة تفضل ساكتة لحد ما الرد يخلص
      const r = await apiStream<any>('/api/agent/ask',
        { message: q, history, stream: true, ...(img ? { image: img.b64, mime_type: img.mime } : {}) },
        (ev) => { if (ev.status) setPhase(t(ev.status)); }).finally(() => setPhase(''));
      setImg(null);
      setMsgs((m) => [...m, { role: 'assistant', content: r.reply || '…', confirmations: r.confirmations || [] }]);
    });
  };

  return (
    <>
      <PageTitle title={t('صائب — مساعد الإدارة')} sub={t('اسأله عن الليدز والفريق والأرقام')}
        extra={mode.data && <Space>
          <Tag color={mode.data.observing ? 'gold' : 'green'}>{mode.data.observing ? t('وضع المراقبة') : t('بينفّذ')}</Tag>
          {isAdmin(me) && <Switch checkedChildren={t('نشط')} unCheckedChildren={t('مراقبة')} checked={!mode.data.observing}
            onChange={(on) => run(() => api('/api/agent/mode', { method: 'POST', body: { mode: on ? 'active' : 'observe' } }), on ? t('صائب بقى نشط') : t('صائب في وضع المراقبة'), mode.reload)} />}
        </Space>} />
      {tel.data && (
        <Row gutter={12} style={{ marginBottom: 12 }}>
          {[[t('أسئلة الأسبوع'), tel.data.runs], [t('نسبة النجاح'), `${tel.data.success_rate ?? 0}%`], [t('متوسط الرد'), t('{0} ث', ((tel.data.latency_ms?.p50 || 0) / 1000).toFixed(1))], [t('الموديل'), (tel.data.models || []).join(t('، '))]]
            .map(([t, v]) => <Col xs={12} md={6} key={t as string}><Card size="small"><Statistic title={t} value={v as any} valueStyle={{ fontSize: 18 }} /></Card></Col>)}
        </Row>
      )}
      {brief.data?.suggestions?.map((s: any) => (
        <Alert key={s.key} type="warning" showIcon style={{ marginBottom: 8 }} message={<Rich text={s.text} />} />
      ))}
      <Card styles={{ body: { padding: 0 } }}>
        <div ref={box} style={{ height: '58vh', overflowY: 'auto', padding: 24 }}>
        {!msgs.length && brief.data?.opener && <Rich text={brief.data.opener} />}
        {msgs.map((m, i) => (
          <div key={i} style={{ display: 'flex', gap: 10, marginBottom: 12, flexDirection: m.role === 'user' ? 'row-reverse' : 'row' }}>
            <Avatar style={{ background: m.role === 'user' ? '#334155' : '#2563EB', flexShrink: 0 }}>{m.role === 'user' ? '👤' : '⚡'}</Avatar>
            <div style={{ maxWidth: '78%', padding: '10px 14px', borderRadius: 14, background: m.role === 'user' ? '#1E293B' : 'rgba(37,99,235,.15)' }}>
              <Rich text={m.content} />
              {m.confirmations?.map((c) => (
                <Card key={c.key} size="small" style={{ marginTop: 8 }} title={c.title || t('إجراء')}>
                  {c.detail && <div>{c.detail}</div>}
                  {c.impact && <Typography.Text type="warning">⚠️ {c.impact}</Typography.Text>}
                  <div><Button size="small" type="primary" style={{ marginTop: 8 }} loading={busy}
                    onClick={() => run(async () => {
                      const r = await api<any>('/api/agent/act', { method: 'POST', body: { key: c.key } });
                      setMsgs((mm) => [...mm, { role: 'assistant', content: r.reply || r.message || t('تمام ✅') }]);
                    })}>{t('نفّذ')}</Button></div>
                </Card>
              ))}
            </div>
          </div>
        ))}
        {busy && <Typography.Text type="secondary" aria-live="polite">{phase || t('صائب بيفكر…')}</Typography.Text>}
        </div>
      </Card>
      <Space wrap style={{ margin: '12px 0' }}>
        {(brief.data?.quick_questions || []).slice(0, 6).map((q: string) => (
          <Button key={q} size="small" onClick={() => ask(q)} disabled={busy}>{q}</Button>
        ))}
      </Space>
      {img && <Tag closable onClose={() => setImg(null)} style={{ marginBottom: 8 }}>📎 {img.name}</Tag>}
      <Space.Compact style={{ width: '100%' }}>
        <Upload showUploadList={false} accept="image/*,application/pdf" beforeUpload={(f) => {
          // نفس حد السيرفر (٥ ميجا) — من غيره المتصفح بيقرا ملف ضخم وبعدين السيرفر يرفضه
          if (f.size > 5 * 1024 * 1024) { window.alert(t('الملف أكبر من ٥ ميجا — صغّره أو ابعت جزء منه')); return false; }
          const r = new FileReader(); r.onload = () => setImg({ b64: String(r.result).split(',')[1], mime: f.type, name: f.name }); r.readAsDataURL(f); return false;
        }}><Button icon={<PaperClipOutlined />} /></Upload>
        <Input.TextArea value={text} onChange={(e) => setText(e.target.value)} autoSize={{ minRows: 1, maxRows: 4 }}
          placeholder={t('اسأل صائب…')} onPressEnter={(e) => { if (!e.shiftKey) { e.preventDefault(); ask(text); } }} />
        <Button type="primary" icon={<SendOutlined />} loading={busy} onClick={() => ask(text)} />
      </Space.Compact>
    </>
  );
}
