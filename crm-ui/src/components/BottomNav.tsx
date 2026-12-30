import { useEffect, useState } from 'react';
import { Drawer, Input } from 'antd';
import { useLocation, useNavigate } from 'react-router';
import { DashboardOutlined, TeamOutlined, WhatsAppOutlined, MessageOutlined, MenuOutlined } from '@ant-design/icons';
import { t } from '../i18n';

const TABS: [string[], string, React.ReactNode][] = [
  [['dashboard'], t('الرئيسية'), <DashboardOutlined />],
  [['leads'], t('الليدز'), <TeamOutlined />],
  [['whatsapp', 'bot-chats'], t('واتساب'), <WhatsAppOutlined />],
  [['chat'], t('الشات'), <MessageOutlined />],
];

type Item = { name: string; path: string; label: string; icon: React.ReactNode; section: string | null };
type Group = [string | null, string, React.ReactNode];

function normalize(text: string) {
  return text.trim().toLowerCase().normalize('NFD').replace(/[ـً-ٕ]/g, '');
}

export function BottomNav({ pages, sections }: { pages: Item[]; sections: Group[] }) {
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const close = () => { setOpen(false); setQuery(''); };
  useEffect(close, [pathname]);
  useEffect(() => {
    if (!open || !window.matchMedia) return;
    const desktop = window.matchMedia('(min-width: 768px)');
    desktop.addEventListener?.('change', close);
    return () => desktop.removeEventListener?.('change', close);
  }, [open]);
  if (!pages.length) return null;

  const active = (path: string) => pathname === path || (path !== '/' && pathname.startsWith(path + '/'));
  const tabs = TABS.flatMap(([names, label, icon]) => {
    const page = names.map(name => pages.find(p => p.name === name)).find(Boolean);
    return page ? [{ path: page.path, label, icon }] : [];
  });
  const more = !tabs.some(tab => active(tab.path));
  const groups: Group[] = [[null, '', null], ...sections];
  const search = normalize(query);
  const visible = groups.flatMap(([id, label]) => {
    const items = pages.filter(p => {
      if (p.section !== id) return false;
      const alias = p.name === 'integrations' ? t('التكاملات') : '';
      return normalize([label, p.label, p.name, alias].join(' ')).includes(search);
    });
    return items.length ? [{ id, label, items }] : [];
  });
  return (
    <>
      <nav className="bottom-nav" aria-label={t('التنقل الرئيسي')}>
        {tabs.map(tab => (
          <button key={tab.path} type="button" className={active(tab.path) ? 'on' : ''}
            aria-current={active(tab.path) ? 'page' : undefined} onClick={() => navigate(tab.path)}>
            {tab.icon}<span>{tab.label}</span>
          </button>
        ))}
        <button type="button" className={more ? 'on' : ''} aria-expanded={open} aria-haspopup="dialog"
          aria-current={more ? 'page' : undefined} onClick={() => setOpen(true)}>
          <MenuOutlined /><span>{t('المزيد')}</span>
        </button>
      </nav>
      <Drawer rootClassName="sections-menu" placement="bottom" height="82dvh" open={open}
        title={t('المزيد')} onClose={close}>
        <Input allowClear value={query} aria-label={t('ابحث في الأقسام')} placeholder={t('ابحث في الأقسام')}
          onChange={event => setQuery(event.target.value)} />
        {!visible.length && <p role="status">{t('لا توجد نتائج')}</p>}
        {visible.map(group => (
          <section key={group.id ?? 'main'}>
            {group.label && <h2>{group.label}</h2>}
            {group.items.map(item => (
              <button key={item.path} type="button" aria-current={active(item.path) ? 'page' : undefined}
                onClick={() => { close(); navigate(item.path); }}>
                {item.icon}{item.label}
              </button>
            ))}
          </section>
        ))}
      </Drawer>
    </>
  );
}
