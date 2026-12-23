import { isEn, setLang, t } from '../i18n';
import { useEffect, useMemo, useState } from 'react';
import { useLogout, useNavigation } from '@refinedev/core';
import { Avatar, Badge, Button, Dropdown, Empty, Grid, Input, Layout, List, Modal, Popover, Space, Tag, Tooltip, Typography, theme } from 'antd';
import {
  BellOutlined, LogoutOutlined, MessageOutlined, MoonOutlined, SearchOutlined, SunOutlined, UserOutlined,
} from '@ant-design/icons';
import { useNavigate } from 'react-router';
import { api, STATUS } from '../api';
import { ago, useApi } from '../hooks';
import { roleAllows, useMe } from '../me';
import { useThemeMode } from '../theme';
import { ROLE } from '../labels';
import { enablePush } from '../push';

export type NavItem = { name: string; path: string; label: string };

/** شريط فوق: بحث شامل (Ctrl+K)، إشعارات، وضع فاتح/غامق، الشات الداخلي، والحساب. */
export function Header({ pages }: { pages: NavItem[] }) {
  const { token } = theme.useToken();
  const { me } = useMe();
  const { mode, toggle } = useThemeMode();
  const { mutate: logout } = useLogout();
  const navigate = useNavigate();
  const [searchOpen, setSearchOpen] = useState(false);
  useEffect(() => {
    // Restore an existing permission/subscription after expiry or server loss.
    // A permission prompt still requires the user's Settings button.
    if (me?.id && 'Notification' in window && Notification.permission === 'granted') {
      enablePush().catch(() => undefined);
    }
  }, [me?.id]);
  const mobile = Grid.useBreakpoint().md === false;

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); setSearchOpen(true); }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  return (
    <Layout.Header style={{
      background: token.colorBgContainer, borderBottom: `1px solid ${token.colorBorderSecondary}`, padding: '0 16px',
      display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12, position: 'sticky', top: 0, zIndex: 10, height: 64,
    }}>
      {/* على الموبايل أيقونة زي الباقيين — الصندوق الفاضي كان شكله خانة بحث بايظة */}
      <Button onClick={() => setSearchOpen(true)} icon={<SearchOutlined />} aria-label={t('دوّر على ليد أو صفحة…')}
        type={mobile ? 'text' : 'default'} className={mobile ? 'hdr-btn' : undefined}
        style={mobile ? undefined : { minWidth: 0, flex: '0 1 320px', justifyContent: 'flex-start', opacity: 0.8 }}>
        <span className="hide-mobile">{t('دوّر على ليد أو صفحة…')} <Tag style={{ marginInlineStart: 8 }}>Ctrl K</Tag></span>
      </Button>
      <Space size={4}>
        {roleAllows(me, 'chat') && <Tooltip title={t('شات الفريق')}><Button type="text" className="hide-mobile" icon={<MessageOutlined />} onClick={() => navigate('/chat')} /></Tooltip>}
        <Notifications />
        <Tooltip title={isEn ? t("العربية") : 'English'}>
          <Button type="text" className="hdr-btn" onClick={() => setLang(isEn ? 'ar' : 'en')} style={{ fontWeight: 700 }}>{isEn ? t("ع") : 'EN'}</Button>
        </Tooltip>
        <Tooltip title={mode === 'dark' ? t('وضع فاتح') : t('وضع غامق')}>
          <Button type="text" className="hdr-btn" icon={mode === 'dark' ? <SunOutlined /> : <MoonOutlined />} onClick={toggle} />
        </Tooltip>
        <Dropdown menu={{
          items: [
            { key: 'me', icon: <UserOutlined />, label: t('حسابي'), onClick: () => navigate('/me') },
            { type: 'divider' },
            { key: 'out', icon: <LogoutOutlined />, danger: true, label: t('تسجيل الخروج'), onClick: () => logout() },
          ],
        }}>
          <Space style={{ cursor: 'pointer', paddingInline: 8, minHeight: 44 }}>
            <Avatar src={me?.avatar_url || undefined} style={{ background: me?.avatar_color || token.colorPrimary }}>{(me?.full_name || '?')[0]}</Avatar>
            <div className="hide-mobile" style={{ lineHeight: 1.2 }}>
              <div style={{ fontWeight: 600 }}>{me?.full_name}</div>
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>{ROLE[me?.role || ''] || ''}</Typography.Text>
            </div>
          </Space>
        </Dropdown>
      </Space>
      <SearchModal open={searchOpen} onClose={() => setSearchOpen(false)} pages={pages} />
    </Layout.Header>
  );
}

function Notifications() {
  const { me } = useMe();
  const navigate = useNavigate();
  const { show } = useNavigation();
  // «المطلوب النهارده» + موافقات مستنية — بيتحدّث كل ٤٥ ثانية
  const leadsAllowed = roleAllows(me, 'leads');
  const today = useApi<any>(leadsAllowed ? '/api/me/today' : null, [], { poll: 45000, live: ['leads'] });
  const wf = useApi<any>(roleAllows(me, 'workflow') ? '/api/workflows?status=pending' : null, [], { poll: 45000, live: ['workflows'] });
  const notices = useApi<any>(roleAllows(me, 'notifications') ? '/api/my/notifications?limit=20' : null, [], { poll: 30000 });
  const items = useMemo(() => {
    const td = leadsAllowed && today.data || {};
    const leads = [...(td.urgent || []).map((l: any) => ({ ...l, _k: 'urgent' })), ...(td.untouched || []).map((l: any) => ({ ...l, _k: 'untouched' })),
      ...(td.stale || []).map((l: any) => ({ ...l, _k: 'stale' }))];
    const out = leads.map((l: any) => ({
      key: 'l' + l.id, title: l.name || l.phone || t('ليد'),
      desc: l._k === 'urgent' ? t('عاجل — مستني ردك') : l._k === 'untouched' ? t('جديد ومحدش لمسه') : t('بقاله فترة من غير متابعة'),
      color: l._k === 'urgent' ? 'red' : l._k === 'untouched' ? 'orange' : 'gold', onClick: () => show('leads', l.id),
    }));
    for (const w of wf.data?.workflows || []) {
      out.push({ key: 'w' + w.id, title: w.title || t('طلب موافقة'), desc: t('من {0} · {1}', w.requester?.full_name || '—', ago(w.created_at)), color: 'blue', onClick: () => navigate('/approvals') });
    }
    for (const event of notices.data?.events || []) {
      out.push({ key: 'n' + event.id,
        title: isEn ? event.title_en || t('تحديث شغل') : event.title,
        desc: `${isEn ? event.message_en || '' : event.message || ''} · ${ago(event.created_at)}`,
        color: 'blue', onClick: () => leadsAllowed && event.metadata?.lead_id
          ? show('leads', event.metadata.lead_id) : navigate('/notifications') });
    }
    return out;
  }, [today.data, wf.data, notices.data, show, navigate, leadsAllowed]);

  return (
    // «bottom» + عرض بحد الشاشة: «bottomLeft» كان بيطلّع نص اللوحة برّه الموبايل
    <Popover trigger="click" placement="bottom" title={t('المطلوب منك')} content={
      <div style={{ width: 'min(320px, calc(100vw - 48px))', maxHeight: 420, overflowY: 'auto' }}>
        <Button block onClick={() => navigate('/notifications')}>{t('كل إشعارات الشغل')}</Button>
        {!items.length ? <Empty description={t('مفيش حاجة مستنياك 👌')} image={Empty.PRESENTED_IMAGE_SIMPLE} /> : (
          <List size="small" dataSource={items} renderItem={(i) => (
            <List.Item style={{ cursor: 'pointer' }} onClick={i.onClick}>
              <List.Item.Meta avatar={<Badge color={i.color} />} title={i.title} description={i.desc} />
            </List.Item>
          )} />
        )}
      </div>
    }>
      <Badge count={items.length} size="small" offset={[-4, 4]}>
        <Button type="text" className="hdr-btn" icon={<BellOutlined />} />
      </Badge>
    </Popover>
  );
}

function SearchModal({ open, onClose, pages }: { open: boolean; onClose: () => void; pages: NavItem[] }) {
  const [q, setQ] = useState('');
  const leadsAllowed = pages.some(p => p.name === 'leads');
  const [leads, setLeads] = useState<any[]>([]);
  const navigate = useNavigate();
  useEffect(() => { if (!open) { setQ(''); setLeads([]); } }, [open]);
  useEffect(() => {
    setLeads([]);
    if (!open || !leadsAllowed || q.trim().length < 2) return;
    let current = true;
    const timer = setTimeout(() => {
      api<any>(`/api/leads?search=${encodeURIComponent(q.trim())}&per_page=8`)
        .then((d) => { if (current) setLeads(d.leads || []); })
        .catch(() => { if (current) setLeads([]); });
    }, 250);
    return () => { current = false; clearTimeout(timer); };
  }, [q, open, leadsAllowed]);
  const pageHits = q.trim() ? pages.filter((p) => p.label.includes(q.trim())) : pages.slice(0, 6);
  const go = (path: string) => { navigate(path); onClose(); };
  return (
    <Modal open={open} onCancel={onClose} footer={null} closable={false} width={560} destroyOnHidden styles={{ body: { padding: 0 } }}>
      <Input autoFocus size="large" prefix={<SearchOutlined />} placeholder={t('اسم ليد، رقم، أو اسم صفحة…')} variant="borderless"
        value={q} onChange={(e) => setQ(e.target.value)} style={{ padding: 16 }}
        onPressEnter={() => { if (leads[0]) go(`/leads/${leads[0].id}`); else if (pageHits[0]) go(pageHits[0].path); }} />
      <div style={{ maxHeight: 420, overflowY: 'auto', padding: '0 8px 8px' }}>
        {!!leads.length && <Typography.Text type="secondary" style={{ padding: '4px 8px', display: 'block' }}>{t('ليدز')}</Typography.Text>}
        {leads.map((l) => (
          <div key={l.id} className="search-hit" onClick={() => go(`/leads/${l.id}`)}>
            <b>{l.name || '—'}</b> <span dir="ltr" style={{ opacity: 0.6 }}>{l.phone}</span>
            <Tag color={STATUS[l.status]?.color} style={{ marginInlineStart: 'auto' }}>{STATUS[l.status]?.label || l.status}</Tag>
          </div>
        ))}
        {!!pageHits.length && <Typography.Text type="secondary" style={{ padding: '4px 8px', display: 'block' }}>{t('صفحات')}</Typography.Text>}
        {pageHits.map((p) => (
          <div key={p.name} className="search-hit" onClick={() => go(p.path)}>{p.label}</div>
        ))}
      </div>
    </Modal>
  );
}
