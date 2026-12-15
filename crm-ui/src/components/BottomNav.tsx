import {companyBrand} from '../companyBrand';
import { useLocation, useNavigate } from 'react-router';
import { DashboardOutlined, TeamOutlined, WhatsAppOutlined, MessageOutlined, MenuOutlined } from '@ant-design/icons';
import { t } from '../i18n';

// شريط سفلي للموبايل (زي أي تطبيق) — بيظهر تحت ٧٦٨px بس.
// «المزيد» بيفتح نفس القايمة الجانبية بتاعة Refine.
const TABS: [string[], string, React.ReactNode][] = [
  [['dashboard'], t('الرئيسية'), <DashboardOutlined />],
  [['leads'], companyBrand.construction?t("العملاء"):t('الليدز'), <TeamOutlined />],
  [['whatsapp', 'bot-chats'], t('واتساب'), <WhatsAppOutlined />],
  [['chat'], t('الشات'), <MessageOutlined />],
];

export function BottomNav({ pages }: { pages: { name: string; path: string }[] }) {
  const nav = useNavigate();
  const { pathname } = useLocation();
  const tabs = TABS.map(([names, label, icon]) => {
    const p = names.map((n) => pages.find((x) => x.name === n)).find(Boolean);
    return p && { path: p.path, label, icon };
  }).filter(Boolean) as { path: string; label: string; icon: React.ReactNode }[];
  const active = (p: string) => (p === '/' ? pathname === '/' : pathname.startsWith(p));
  const openMenu = () => (document.querySelector('.ant-layout-has-sider > button.ant-btn') as HTMLButtonElement | null)?.click();
  return (
    <nav className="bottom-nav">
      {tabs.map((x) => (
        <button key={x.path} className={active(x.path) ? 'on' : ''} onClick={() => nav(x.path)}>
          {x.icon}<span>{x.label}</span>
        </button>
      ))}
      <button onClick={openMenu}><MenuOutlined /><span>{t('المزيد')}</span></button>
    </nav>
  );
}
