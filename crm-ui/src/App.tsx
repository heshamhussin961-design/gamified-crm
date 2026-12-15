declare const __CONTRACTOR_BUILD__: boolean;
import { companyBrand } from './companyBrand';
import { AccessNotice } from './components/AccessNotice';
import { t } from './i18n';
import { lazy, Suspense, useMemo } from 'react';
import { Refine, Authenticated } from '@refinedev/core';
import { ThemedLayout, ThemedSider, ErrorComponent, useNotificationProvider } from '@refinedev/antd';
import routerProvider, { CatchAllNavigate, NavigateToResource } from '@refinedev/react-router';
import { BrowserRouter, Outlet, Route, Routes } from 'react-router';
import { App as AntdApp, ConfigProvider, Empty, Grid, Spin, theme } from 'antd';
import arEG from 'antd/locale/ar_EG';
import enUS from 'antd/locale/en_US';
import { dir, isEn } from './i18n';
import { cspNonce } from './csp';
import {
  DashboardOutlined, TeamOutlined, MessageOutlined, InboxOutlined, SendOutlined, CodeOutlined, WalletOutlined,
  DollarOutlined, NotificationOutlined, FolderOutlined, WhatsAppOutlined, RobotOutlined, UserOutlined,
  ClockCircleOutlined, CheckSquareOutlined, TrophyOutlined, HeartOutlined, LineChartOutlined, CalendarOutlined,
  FileTextOutlined, ExportOutlined, UserSwitchOutlined, ThunderboltOutlined, HistoryOutlined, SlidersOutlined,
  LinkOutlined, DatabaseOutlined, MobileOutlined, SafetyOutlined, IdcardOutlined, ShoppingOutlined, BulbOutlined,
  BarChartOutlined, SettingOutlined, ApiOutlined, AimOutlined, ScheduleOutlined, SolutionOutlined, CommentOutlined,
  FireOutlined, AppstoreOutlined, NodeIndexOutlined, CrownOutlined, FundOutlined, HomeOutlined, ShopOutlined, BankOutlined,
  ApartmentOutlined, UsergroupAddOutlined, FolderOpenOutlined, EnvironmentOutlined, GiftOutlined,
} from '@ant-design/icons';
import '@refinedev/antd/dist/reset.css';

import { authProvider, dataProvider } from './providers';
import { MeProvider, roleAllows, useMe } from './me';
import { ThemeModeProvider, useThemeMode } from './theme';
import { Header } from './components/Header';
import { BottomNav } from './components/BottomNav';
import { LoginPage } from './pages/Login';

// كل شاشة بتتحمّل لما تتفتح — الحزمة الواحدة كانت ٢٫٨ ميجا والسيستم «بيهنج» في أول فتحة
const ConstructionPage = lazy(() => import('./pages/Construction').then(m=>({default:m.ConstructionPage})));
const DashboardPage = __CONTRACTOR_BUILD__ ? () => null : lazy(() => import('./pages/Dashboard').then((m) => ({ default: m.DashboardPage })));
const NotificationsPage = lazy(() => import('./pages/Notifications').then((m) => ({ default: m.NotificationsPage })));
const LeadsList = __CONTRACTOR_BUILD__ ? () => null : lazy(() => import('./pages/LeadsList').then((m) => ({ default: m.LeadsList })));
const LeadShow = __CONTRACTOR_BUILD__ ? () => null : lazy(() => import('./pages/LeadShow').then((m) => ({ default: m.LeadShow })));
const LeadPoolPage = __CONTRACTOR_BUILD__ ? () => null : lazy(() => import('./pages/LeadPool').then((m) => ({ default: m.LeadPoolPage })));
const DistributePage = __CONTRACTOR_BUILD__ ? () => null : lazy(() => import('./pages/Distribute').then((m) => ({ default: m.DistributePage })));
const AccountsPage = lazy(() => import('./pages/Accounts').then((m) => ({ default: m.AccountsPage })));
const TransactionsPage = __CONTRACTOR_BUILD__ ? () => null : lazy(() => import('./pages/Transactions').then((m) => ({ default: m.TransactionsPage })));
const AdsPage = lazy(() => import('./pages/Marketing').then((m) => ({ default: m.AdsPage })));
const CampaignsPage = lazy(() => import('./pages/Marketing').then((m) => ({ default: m.CampaignsPage })));
const BotChatsPage = lazy(() => import('./pages/WhatsApp').then((m) => ({ default: m.BotChatsPage })));
const IntegrationsPage = lazy(() => import('./pages/WhatsApp').then((m) => ({ default: m.IntegrationsPage })));
const JobAppsPage = lazy(() => import('./pages/WhatsApp').then((m) => ({ default: m.JobAppsPage })));
const WhatsAppPage = lazy(() => import('./pages/WhatsApp').then((m) => ({ default: m.WhatsAppPage })));
const AttendancePage = lazy(() => import('./pages/Team').then((m) => ({ default: m.AttendancePage })));
const EmpReportPage = lazy(() => import('./pages/Team').then((m) => ({ default: m.EmpReportPage })));
const LeaderboardPage = lazy(() => import('./pages/Team').then((m) => ({ default: m.LeaderboardPage })));
const PartnershipsPage = lazy(() => import('./pages/Team').then((m) => ({ default: m.PartnershipsPage })));
const TargetsPage = lazy(() => import('./pages/Team').then((m) => ({ default: m.TargetsPage })));
const TeamPage = lazy(() => import('./pages/Team').then((m) => ({ default: m.TeamPage })));
const WorkflowPage = lazy(() => import('./pages/Team').then((m) => ({ default: m.WorkflowPage })));
const ActivityPage = __CONTRACTOR_BUILD__ ? () => null : lazy(() => import('./pages/Reports').then((m) => ({ default: m.ActivityPage })));
const AiReportPage = __CONTRACTOR_BUILD__ ? () => null : lazy(() => import('./pages/Reports').then((m) => ({ default: m.AiReportPage })));
const KpiPage = __CONTRACTOR_BUILD__ ? () => null : lazy(() => import('./pages/Reports').then((m) => ({ default: m.KpiPage })));
const MasterReportPage = __CONTRACTOR_BUILD__ ? () => null : lazy(() => import('./pages/Reports').then((m) => ({ default: m.MasterReportPage })));
const ReportsCenterPage = __CONTRACTOR_BUILD__ ? () => null : lazy(() => import('./pages/Reports').then((m) => ({ default: m.ReportsCenterPage })));
const StaffReportPage = __CONTRACTOR_BUILD__ ? () => null : lazy(() => import('./pages/Reports').then((m) => ({ default: m.StaffReportPage })));
const WeeklyReportPage = __CONTRACTOR_BUILD__ ? () => null : lazy(() => import('./pages/Reports').then((m) => ({ default: m.WeeklyReportPage })));
const AgentChatPage = lazy(() => import('./pages/AgentChat').then((m) => ({ default: m.AgentChatPage })));
const RentalSettingsPage = __CONTRACTOR_BUILD__ ? () => null : lazy(() => import('./pages/RentalSettings').then((m) => ({ default: m.RentalSettingsPage })));
const AuditPage = lazy(() => import('./pages/Settings').then((m) => ({ default: m.AuditPage })));
const ClientVersionsPage = lazy(() => import('./pages/Settings').then((m) => ({ default: m.ClientVersionsPage })));
const CustomFieldsPage = lazy(() => import('./pages/Settings').then((m) => ({ default: m.CustomFieldsPage })));
const DatabasePage = lazy(() => import('./pages/Settings').then((m) => ({ default: m.DatabasePage })));
const MyAccountPage = lazy(() => import('./pages/Settings').then((m) => ({ default: m.MyAccountPage })));
const WebhooksPage = lazy(() => import('./pages/Settings').then((m) => ({ default: m.WebhooksPage })));
const ChatPage = lazy(() => import('./pages/Game').then((m) => ({ default: m.ChatPage })));
const FeedPage = lazy(() => import('./pages/Game').then((m) => ({ default: m.FeedPage })));
const GamePage = lazy(() => import('./pages/Game').then((m) => ({ default: m.GamePage })));
const SolutionsPage = __CONTRACTOR_BUILD__ ? () => null : lazy(() => import('./pages/Solutions').then((m) => ({ default: m.SolutionsPage })));
const ArchivePage = __CONTRACTOR_BUILD__ ? () => null : lazy(() => import('./pages/RealEstate').then((m) => ({ default: m.ArchivePage })));
const DevelopersPage = __CONTRACTOR_BUILD__ ? () => null : lazy(() => import('./pages/RealEstate').then((m) => ({ default: m.DevelopersPage })));
const ExternalSalesPage = __CONTRACTOR_BUILD__ ? () => null : lazy(() => import('./pages/RealEstate').then((m) => ({ default: m.ExternalSalesPage })));
const ListingsPage = __CONTRACTOR_BUILD__ ? () => null : lazy(() => import('./pages/RealEstate').then((m) => ({ default: m.ListingsPage })));
const MapPage = __CONTRACTOR_BUILD__ ? () => null : lazy(() => import('./pages/RealEstate').then((m) => ({ default: m.MapPage })));
const OffersPage = __CONTRACTOR_BUILD__ ? () => null : lazy(() => import('./pages/RealEstate').then((m) => ({ default: m.OffersPage })));
const OffplanPage = __CONTRACTOR_BUILD__ ? () => null : lazy(() => import('./pages/RealEstate').then((m) => ({ default: m.OffplanPage })));
const MarketDataPage = __CONTRACTOR_BUILD__ ? () => null : lazy(() => import('./pages/MarketData').then((m) => ({ default: m.MarketDataPage })));
const OffplanProjectPage = __CONTRACTOR_BUILD__ ? () => null : lazy(() => import('./components/OffplanCatalog').then((m) => ({ default: m.OffplanProjectPage })));
const OwnersPage = __CONTRACTOR_BUILD__ ? () => null : lazy(() => import('./pages/RealEstate').then((m) => ({ default: m.OwnersPage })));

const AR: Record<string, string> = {
  'buttons.logout': t('تسجيل الخروج'), 'buttons.refresh': t('تحديث'), 'buttons.show': t('عرض'),
  'pages.error.info': t('الصفحة دي مش موجودة'), 'pages.error.backHome': t('رجوع للرئيسية'), 'notifications.error': t('حصلت مشكلة'),
};

// كل شاشة: [اسم (نفس اسم الواجهة القديمة للصلاحيات)، مسار، عنوان، أيقونة، القسم، المكوّن]
type Page = [string, string, string, React.ReactNode, string | null, React.ReactNode];
const PAGES: Page[] = [
  ['dashboard', '/', t('الرئيسية'), <DashboardOutlined />, null, <DashboardPage />],
  ['construction', '/construction', t('إدارة الإنشاءات'), <FolderOutlined />, null, <ConstructionPage />],
  ['leads', '/leads', t('الليدز'), <TeamOutlined />, 'sec-sales', <LeadsList />],
  ['offers', '/offers', t('العروض'), <GiftOutlined />, 'sec-sales', <OffersPage />],
  ['lead-pool', '/lead-pool', t('أرشيف الليدز'), <InboxOutlined />, 'sec-sales', <LeadPoolPage />],
  ['distribute', '/distribute', t('توزيع الليدز'), <SendOutlined />, 'sec-sales', <DistributePage />],
  ['listings', '/listings', t('العقارات'), <HomeOutlined />, 'sec-props', <ListingsPage />],
  ['owners', '/owners', t('الملّاك'), <UsergroupAddOutlined />, 'sec-props', <OwnersPage />],
  ['offplan', '/offplan', t('المشاريع'), <ApartmentOutlined />, 'sec-props', <OffplanPage />],
  ['market-data', '/market-data', t('السوق وحركات البيع'), <BarChartOutlined />, 'sec-props', <MarketDataPage />],
  ['developers', '/developers', t('دليل المطورين'), <BankOutlined />, 'sec-props', <DevelopersPage />],
  ['external-sales', '/external-sales', t('سيلز خارجي'), <ShopOutlined />, 'sec-props', <ExternalSalesPage />],
  ['map', '/map-view', t('الخريطة'), <EnvironmentOutlined />, 'sec-props', <MapPage />],
  ['archive', '/archive', t('الأرشيف'), <FolderOpenOutlined />, 'sec-props', <ArchivePage />],
  ['accounts', '/accounts', t('لوحة الحسابات'), <WalletOutlined />, 'sec-money', <AccountsPage />],
  ['transactions', '/deals', t('الصفقات والعقود'), <DollarOutlined />, 'sec-money', <TransactionsPage />],
  ['ads', '/ads', t('الإعلانات'), <NotificationOutlined />, 'sec-marketing', <AdsPage />],
  ['campaigns', '/campaigns', t('الحملات'), <FolderOutlined />, 'sec-marketing', <CampaignsPage />],
  ['whatsapp', '/whatsapp', t('واتساب'), <WhatsAppOutlined />, 'sec-wa', <WhatsAppPage />],
  ['agent-chat', '/agent', t('إيجنتات الصائب'), <ThunderboltOutlined />, 'sec-wa', <AgentChatPage />],
  ['bot-chats', '/bot-chats', t('محادثات البوتات'), <RobotOutlined />, 'sec-wa', <BotChatsPage />],
  ['job-apps', '/job-apps', t('طلبات التوظيف'), <SolutionOutlined />, 'sec-wa', <JobAppsPage />],
  ['integrations', '/integrations', t('الربط'), <NodeIndexOutlined />, 'sec-wa', <IntegrationsPage />],
  ['team', '/team', t('الفريق'), <UserOutlined />, 'sec-team', <TeamPage />],
  ['attendance', '/attendance', t('الحضور والانصراف'), <ClockCircleOutlined />, 'sec-team', <AttendancePage />],
  ['workflow', '/approvals', t('الموافقات'), <CheckSquareOutlined />, 'sec-team', <WorkflowPage />],
  ['targets', '/targets', t('التارجت'), <AimOutlined />, 'sec-team', <TargetsPage />],
  ['chat', '/chat', t('شات الفريق'), <CommentOutlined />, 'sec-team', <ChatPage />],
  ['leaderboard', '/leaderboard', t('لوحة الشرف'), <TrophyOutlined />, 'sec-team', <LeaderboardPage />],
  ['game', '/game', t('اللعبة'), <CrownOutlined />, 'sec-team', <GamePage />],
  ['feed', '/feed', t('آخر الأحداث'), <FireOutlined />, 'sec-team', <FeedPage />],
  ['partnerships', '/partnerships', t('الشراكات'), <HeartOutlined />, 'sec-team', <PartnershipsPage />],
  ['kpi', '/kpi', t('مؤشرات الأداء'), <LineChartOutlined />, 'sec-reports', <KpiPage />],
  ['weekly-report', '/weekly', t('الأداء الأسبوعي'), <CalendarOutlined />, 'sec-reports', <WeeklyReportPage />],
  ['master-report', '/master', t('التقرير الشامل'), <FileTextOutlined />, 'sec-reports', <MasterReportPage />],
  ['reports-center', '/reports', t('مركز التقارير'), <ExportOutlined />, 'sec-reports', <ReportsCenterPage />],
  ['staff-report', '/staff', t('تقييم الموظفين'), <UserSwitchOutlined />, 'sec-reports', <StaffReportPage />],
  ['emp-report', '/emp-report', t('تقرير الموظفين'), <FundOutlined />, 'sec-reports', <EmpReportPage />],
  ['ai-report', '/ai', t('تقييم AI'), <BulbOutlined />, 'sec-reports', <AiReportPage />],
  ['solutions', '/departments', t('الأقسام'), <AppstoreOutlined />, 'sec-reports', <SolutionsPage />],
  ['activity', '/activity', t('سجل النشاط'), <HistoryOutlined />, 'sec-reports', <ActivityPage />],
  ['rental-settings', '/rental-settings', t('أسعار واشتراكات النظام'), <DollarOutlined />, 'sec-settings', <RentalSettingsPage />],
  ['customfields', '/custom-fields', t('حقول مخصصة'), <SlidersOutlined />, 'sec-settings', <CustomFieldsPage />],
  ['webhooks', '/webhooks', t('وصلات الربط'), <LinkOutlined />, 'sec-settings', <WebhooksPage />],
  ['database', '/database', t('قاعدة البيانات'), <DatabaseOutlined />, 'sec-settings', <DatabasePage />],
  ['client-versions', '/versions', t('نسخ الأجهزة'), <MobileOutlined />, 'sec-settings', <ClientVersionsPage />],
  ['audit', '/audit', t('سجل الأدمن'), <SafetyOutlined />, 'sec-settings', <AuditPage />],
  ['my-account', '/me', t('حسابي'), <IdcardOutlined />, null, <MyAccountPage />],
];

const Home = lazy(()=>import('./pages/Contracting').then(m=>({default:m.Dashboard})));
const Sales = lazy(()=>import('./pages/Contracting').then(m=>({default:m.Sales})));
const Reports = lazy(()=>import('./pages/Contracting').then(m=>({default:m.Reports})));
const shared = new Set(['construction','accounts','ads','campaigns','whatsapp','job-apps','integrations',
  'team','attendance','workflow','chat','audit','my-account','agent-chat']);
const constructionPages:Page[]=[
  ['dashboard','/',t("لوحة المقاولات"),<DashboardOutlined/>,null,<Home/>],
  ['leads','/leads',t("العملاء وطلبات الأعمال"),<TeamOutlined/>,'sec-sales',<Sales/>],
  ['reports-center','/reports',t("تقارير المشاريع"),<BarChartOutlined/>,'sec-reports',<Reports/>],
  ...PAGES.filter(([name])=>shared.has(name)),
];
const SECTIONS: [string, string, React.ReactNode][] = [
  ['sec-sales', t('المبيعات'), <ShoppingOutlined />],
  ['sec-props', t('العقارات'), <HomeOutlined />],
  ['sec-money', t('الحسابات'), <WalletOutlined />],
  ['sec-marketing', t('التسويق'), <NotificationOutlined />],
  ['sec-wa', t('واتساب والبوت'), <ApiOutlined />],
  ['sec-team', t('الفريق'), <TeamOutlined />],
  ['sec-reports', t('التقارير'), <BarChartOutlined />],
  ['sec-settings', t('الإعدادات'), <SettingOutlined />],
];

// شاشات جديدة مش في قايمة الصلاحيات القديمة — بتاخد صلاحية أقرب شاشة ليها
const ALIAS: Record<string, string> = { targets: 'team' };

const Title = ({ collapsed }: { collapsed: boolean }) => (
  <div className="brand-title">
    {companyBrand.logo_url && <img src={companyBrand.logo_url} alt="" />}
    {!collapsed && <span>{companyBrand.construction?companyBrand.company_name+' ERP + CRM':t('الصائب CRM')}</span>}
  </div>
);

function Shell() {
  const { me } = useMe();
  const { mode } = useThemeMode();
  // الموبايل: الأزرار والخانات أطول سوا (لمسة أسهل، وزرار البحث على نفس طول الخانة)
  const mobile = Grid.useBreakpoint().md === false;
  const pages=companyBrand.construction?constructionPages:PAGES;
  const visible = pages.filter(p => {
    if(companyBrand.construction){
      if(!me)return p[0]==='dashboard';
      if(p[0]==='reports-center')return ['admin','owner','manager','accountant','sales_agent'].includes(me.role);
      if(p[0]==='agent-chat')return ['admin','owner','manager','accountant'].includes(me.role);
    }
    if(p[0]==='construction')return companyBrand.construction && !!me && ['owner','admin','manager','accountant','sales_agent'].includes(me.role);
    return !me || roleAllows(me, ALIAS[p[0]] || p[0]);
  });
  const resources = useMemo(() => {
    const res = ([name, path, label, icon, parent]: Page) => ({
      name, list: path, ...(name === 'leads' ? { show: '/leads/:id' } : {}), meta: { label, icon, ...(parent ? { parent } : {}) },
    });
    return [
      ...visible.filter((p) => p[0] === 'dashboard' || p[0] === 'construction').map(res),
      ...SECTIONS.flatMap(([name, label, icon]) => {
        const kids = visible.filter((p) => p[4] === name);
        return kids.length ? [{ name, meta: { label, icon } }, ...kids.map(res)] : [];
      }),
      ...visible.filter((p) => p[0] === 'my-account').map(res),
    ];
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [me?.role, me?.perms?.marketing]);

  return (
    <ConfigProvider
      csp={{ nonce: cspNonce }}
      direction={dir}
      locale={isEn ? enUS : arEG}
      renderEmpty={() => <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={t('مفيش بيانات لسه')} />}
      theme={{
        algorithm: mode === 'dark' ? theme.darkAlgorithm : theme.defaultAlgorithm,
        token: {
          colorPrimary: '#2563EB',
          ...(mode === 'dark' ? { colorBgBase: '#0A0F1F', colorBgContainer: '#0F172A', colorBgElevated: '#111A2E', colorTextPlaceholder: 'rgba(226,232,240,.55)' } : { colorBgLayout: '#F1F5F9' }),
          ...(mobile ? { controlHeight: 40 } : {}),
          borderRadius: 10,
          fontFamily: "'IBM Plex Sans Arabic', Tahoma, sans-serif",
        },
      }}
    >
      <AntdApp>
        <Refine
          routerProvider={routerProvider}
          dataProvider={dataProvider}
          authProvider={authProvider}
          notificationProvider={useNotificationProvider}
          i18nProvider={{ translate: (key: string, _o?: any, def?: string) => AR[key] ?? def ?? key, changeLocale: async () => {}, getLocale: () => 'ar' }}
          options={{ syncWithLocation: true, disableTelemetry: true }}
          resources={resources}
        >
          <Routes>
            <Route
              element={
                <Authenticated key="app" fallback={<CatchAllNavigate to="/login" />}>
                  <ThemedLayout Title={Title}
                    Header={() => <Header pages={visible.map(([name, path, label]) => ({ name, path, label }))} />}
                    Sider={(p) => <ThemedSider {...p} Title={Title} render={({ items }) => <>{items}</>} />}>
                    <div className="page-fade"><AccessNotice /><Suspense fallback={<div style={{ padding: 48, textAlign: 'center' }}><Spin /></div>}><Outlet /></Suspense></div>
                    <BottomNav pages={visible.map(([name, path]) => ({ name, path }))} />
                  </ThemedLayout>
                </Authenticated>
              }
            >
              {(companyBrand.construction?visible:pages).map(([name, path, , , , el]) => (path === '/' ? <Route key={name} index element={el} /> : <Route key={name} path={path} element={el} />))}
              {visible.some(p=>p[0]==='leads')&&<Route path="/leads/:id" element={companyBrand.construction?<Sales/>:<LeadShow />} />}
              <Route path="/notifications" element={<NotificationsPage />} />
              {!companyBrand.construction&&<Route path="/offplan/:id" element={<OffplanProjectPage />} />}
              <Route path="*" element={companyBrand.construction?me?<NavigateToResource resource="dashboard" />:<Spin/>:<ErrorComponent />} />
            </Route>
            <Route element={<Authenticated key="auth" fallback={<Outlet />}><NavigateToResource resource="dashboard" /></Authenticated>}>
              <Route path="/login" element={<LoginPage />} />
            </Route>
          </Routes>
        </Refine>
      </AntdApp>
    </ConfigProvider>
  );
}

export default function App() {
  return (
    <BrowserRouter basename="/app">
      <ThemeModeProvider>
        <MeProvider>
          <Shell />
        </MeProvider>
      </ThemeModeProvider>
    </BrowserRouter>
  );
}
