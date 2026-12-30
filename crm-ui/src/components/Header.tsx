import { useMotion } from '../useMotion';
import { DensityButton } from '../WorkspaceTools';
import { isEn, setLang, t } from '../i18n';
import { useEffect, useMemo, useState } from 'react';
import { useLogout, useNavigation } from '@refinedev/core';
import { Avatar, Badge, Button, Dropdown, Empty, Grid, Input, Layout, List, Modal, Popover, Space, Tag, Tooltip, Typography, theme } from 'antd';
import {
  PlayCircleOutlined, PauseCircleOutlined, BellOutlined, LogoutOutlined, MessageOutlined, MoonOutlined, SearchOutlined, SunOutlined, UserOutlined,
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
  const motion=useMotion();
  const { mutate: logout } = useLogout();
  const navigate = useNavigate();
  const [searchOpen, setSearchOpen] = useState(false);
  useEffect(() => {
    // Restore an existing permission/subscription after expiry or server loss.
    // A permission prompt still requires the user's Settings button.
    if (me?.id && !document.getElementById('office-scope') && 'Notification' in window && Notification.permission === 'granted') {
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
      <Button onClick={() => setSearchOpen(true)} icon={<SearchOutlined />} aria-label={roleAllows(me, 'leads') ? t('دوّر على ليد أو صفحة…') : t('بحث في الصفحات')}
        type={mobile ? 'text' : 'default'} className={mobile ? 'hdr-btn ws-open-search' : 'ws-open-search'}
        style={mobile ? undefined : { minWidth: 0, flex: '0 1 320px', justifyContent: 'flex-start', opacity: 0.8 }}>
        <span className="hide-mobile">{roleAllows(me, 'leads') ? t('دوّر على ليد أو صفحة…') : t('بحث في الصفحات')} <Tag style={{ marginInlineStart: 8 }}>Ctrl K</Tag></span>
      </Button>
      <Space size={4}>
        <DensityButton english={isEn}/>
        {roleAllows(me, 'chat') && <Tooltip title={t('شات الفريق')}><Button type="text" className="hide-mobile" aria-label={t('شات الفريق')} icon={<MessageOutlined />} onClick={() => navigate('/chat')} /></Tooltip>}
        <Notifications key={JSON.stringify([me?.id, me?.role])} />
        <Tooltip title={isEn ? t("العربية") : 'English'}>
          <Button type="text" className="hdr-btn" onClick={() => setLang(isEn ? 'ar' : 'en')} aria-label={isEn ? t('العربية') : 'English'} style={{ fontWeight: 700 }}>{isEn ? t("ع") : 'EN'}</Button>
        </Tooltip>
        <Tooltip title={mode === 'dark' ? t('وضع فاتح') : t('وضع غامق')}>
          <Button type="text" className="hdr-btn" aria-label={mode === 'dark' ? t('وضع فاتح') : t('وضع غامق')} icon={mode === 'dark' ? <SunOutlined /> : <MoonOutlined />} onClick={toggle} />
        </Tooltip>
        <Dropdown trigger={['click']} menu={{
          items: [
            { key: 'me', icon: <UserOutlined />, label: t('حسابي'), onClick: () => navigate('/me') },
            { key: 'motion', disabled:motion.reduced, icon:motion.enabled?<PauseCircleOutlined/>:<PlayCircleOutlined/>,
              label:motion.reduced?t('تقليل الحركة مفعّل على الجهاز'):motion.enabled?t('إيقاف حركة الواجهة'):t('تشغيل حركة الواجهة'), onClick:motion.toggle },
            { type: 'divider' },
            { key: 'out', icon: <LogoutOutlined />, danger: true, label: t('تسجيل الخروج'), onClick: () => logout() },
          ],
        }}>
          <Space role="button" tabIndex={0} aria-label={t('حسابي')} onKeyDown={e=>{ if(e.key==='Enter'||e.key===' '){e.preventDefault(); e.currentTarget.click();} }} style={{ cursor: 'pointer', paddingInline: 8, minHeight: 44 }}>
            <Avatar src={me?.avatar_url || undefined} style={{ background: me?.avatar_color || token.colorPrimary }}>{(me?.full_name || '?')[0]}</Avatar>
            <div className="hide-mobile" style={{ lineHeight: 1.2 }}>
              <div style={{ fontWeight: 600 }}>{me?.full_name}</div>
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>{ROLE[me?.role || ''] || ''}</Typography.Text>
            </div>
          </Space>
        </Dropdown>
      </Space>
      <SearchModal key={JSON.stringify([me?.id, me?.role])} open={searchOpen} onClose={() => setSearchOpen(false)} pages={pages} />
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
  // The isolated preview intentionally omits notification delivery.
  const noticeAccess = !document.getElementById('office-scope') && roleAllows(me, 'notifications');
  const notices = useApi<any>(noticeAccess ? '/api/my/notifications?limit=20' : null, [], { poll: 30000 });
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
    for (const event of noticeAccess && notices.data?.events || []) {
      out.push({ key: 'n' + event.id,
        title: isEn ? event.title_en || t('تحديث شغل') : event.title,
        desc: `${isEn ? event.message_en || '' : event.message || ''} · ${ago(event.created_at)}`,
        color: 'blue', onClick: () => leadsAllowed && event.metadata?.lead_id
          ? show('leads', event.metadata.lead_id) : navigate('/notifications') });
    }
    return out;
  }, [today.data, wf.data, notices.data, noticeAccess, show, navigate, leadsAllowed]);

  return (
    // «bottom» + عرض بحد الشاشة: «bottomLeft» كان بيطلّع نص اللوحة برّه الموبايل
    <Popover trigger="click" placement="bottom" title={t('المطلوب منك')} content={
      <div style={{ width: 'min(320px, calc(100vw - 48px))', maxHeight: 420, overflowY: 'auto' }}>
        {noticeAccess && <Button block onClick={() => navigate('/notifications')}>{t('كل إشعارات الشغل')}</Button>}
        {!items.length ? <Empty description={t('مفيش حاجة مستنياك 👌')} image={Empty.PRESENTED_IMAGE_SIMPLE} /> : (
          <List size="small" dataSource={items} renderItem={(i) => (
            <List.Item style={{ cursor: 'pointer' }} role="button" tabIndex={0} onClick={i.onClick}
              onKeyDown={e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();i.onClick();}}}>
              <List.Item.Meta avatar={<Badge color={i.color} />} title={i.title} description={i.desc} />
            </List.Item>
          )} />
        )}
      </div>
    }>
      <Badge count={items.length} size="small" offset={[isEn ? -11 : 11, 10]}>
        <Button type="text" className="hdr-btn" aria-label={t('الإشعارات')} icon={<BellOutlined />} />
      </Badge>
    </Popover>
  );
}

function SearchModal({ open, onClose, pages }: { open: boolean; onClose: () => void; pages: NavItem[] }) {
  const [q, setQ] = useState('');
  const [result, setResult] = useState<{query:string; rows:any[]; failed?:boolean} | null>(null);
  const navigate = useNavigate();
  const term = q.trim();
  const { me } = useMe();
  const canSearchLeads = roleAllows(me, 'leads');
  const shouldQuery = open && canSearchLeads && term.length>=2;
  const current = shouldQuery && result?.query===term ? result : null;
  const leads = current?.rows || [];
  useEffect(() => { if (!open) { setQ(''); setResult(null); } }, [open]);
  useEffect(() => {
    if (!shouldQuery) return;
    let live = true;
    const timer = setTimeout(() => {
      api<any>(`/api/leads?search=${encodeURIComponent(term)}&per_page=8`)
        .then(d=>{if(live) setResult({query:term,rows:d.leads||[]});})
        .catch(()=>{if(live) setResult({query:term,rows:[],failed:true});});
    }, 250);
    return () => { live=false;clearTimeout(timer); };
  }, [term,shouldQuery]);
  const pageHits = term ? pages.filter(p=>p.label.toLowerCase().includes(term.toLowerCase())) : pages.slice(0,6);
  const go = (path:string) => {navigate(path);onClose();};
  function move(event:React.KeyboardEvent<HTMLDivElement>){
    if(event.key!=='ArrowDown'&&event.key!=='ArrowUp') return;
    const hits=Array.from(event.currentTarget.querySelectorAll<HTMLElement>('input,button.search-hit'));
    if(hits.length<2) return;
    event.preventDefault();
    const at=hits.indexOf(document.activeElement as HTMLElement);
    hits[(at+hits.length+(event.key==='ArrowDown'?1:-1))%hits.length].focus();
  }
  return (
    <Modal open={open} onCancel={onClose} footer={null} closable={false} width={560} destroyOnHidden styles={{body:{padding:0}}}>
      <div className="ws-finder" onKeyDown={move}>
        <Input autoFocus size="large" prefix={<SearchOutlined/>} aria-label={canSearchLeads ? t('اسم ليد، رقم، أو اسم صفحة…') : t('بحث في الصفحات')}
          placeholder={canSearchLeads ? t('اسم ليد، رقم، أو اسم صفحة…') : t('بحث في الصفحات')} variant="borderless"
          value={q} onChange={e=>setQ(e.target.value)} allowClear style={{padding:16}}
          onPressEnter={e=>{ if(e.nativeEvent.isComposing)return;
            if(leads[0])go(`/leads/${leads[0].id}`);else if(pageHits[0])go(pageHits[0].path); }}/>
        <div className="ws-results">
          <div role="status" aria-live="polite">
            {shouldQuery&&!current?t('جاري التحميل…'):current?.failed?t('تعذر البحث في الليدز'):term&&!leads.length&&!pageHits.length?t('لا توجد نتائج'):null}
          </div>
          {!!leads.length&&<Typography.Text type="secondary">{t('ليدز')}</Typography.Text>}
          {leads.map(l=>(
            <button type="button" key={l.id} className="search-hit" onClick={()=>go(`/leads/${l.id}`)}>
              <b>{l.name||'—'}</b> <span dir="ltr">{l.phone}</span>
              <Tag color={STATUS[l.status]?.color} style={{marginInlineStart:'auto'}}>{STATUS[l.status]?.label||l.status}</Tag>
            </button>
          ))}
          {!!pageHits.length&&<Typography.Text type="secondary">{t('صفحات')}</Typography.Text>}
          {pageHits.map(p=><button type="button" key={p.name} className="search-hit" onClick={()=>go(p.path)}>{p.label}</button>)}
        </div>
      </div>
    </Modal>
  );
}
