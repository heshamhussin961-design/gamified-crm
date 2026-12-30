import { useWorkspaceEntrance } from './CoastScene';
import { ClusterOutlined as OfficeIcon } from '@ant-design/icons';
import { companyBrand } from './companyBrand';
import { AccessNotice } from './components/AccessNotice';
import { t } from './i18n';
import { lazy, Suspense, useMemo } from 'react';
import { Refine, Authenticated } from '@refinedev/core';
import { ThemedLayout, ThemedSider, ErrorComponent, useNotificationProvider } from '@refinedev/antd';
import routerProvider, { CatchAllNavigate, NavigateToResource } from '@refinedev/react-router';
import { BrowserRouter, Navigate, Outlet, Route, Routes, useLocation } from 'react-router';
import { App as AntdApp, Alert, Button, ConfigProvider, Empty, Grid, Spin } from 'antd';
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
import { legacyDestination } from './pageAccess';
import { MeProvider, roleAllows, useMe } from './me';
import { ThemeModeProvider, useWorkspaceTheme } from './theme';
import { Header } from './components/Header';
import { SectionContext } from './components/SectionLayout';
import { BottomNav } from './components/BottomNav';
import { LoginPage } from './pages/Login';

// كل شاشة بتتحمّل لما تتفتح — الحزمة الواحدة كانت ٢٫٨ ميجا والسيستم «بيهنج» في أول فتحة
const DashboardPage = lazy(() => import('./pages/Dashboard').then((m) => ({ default: m.DashboardPage })));
const NotificationsPage = lazy(() => import('./pages/Notifications').then((m) => ({ default: m.NotificationsPage })));
const LeadsList = lazy(() => import('./pages/LeadsList').then((m) => ({ default: m.LeadsList })));
const LeadShow = lazy(() => import('./pages/LeadShow').then((m) => ({ default: m.LeadShow })));
const LeadPoolPage = lazy(() => import('./pages/LeadPool').then((m) => ({ default: m.LeadPoolPage })));
const DistributePage = lazy(() => import('./pages/Distribute').then((m) => ({ default: m.DistributePage })));
const AccountsPage = lazy(() => import('./pages/Accounts').then((m) => ({ default: m.AccountsPage })));
const TransactionsPage = lazy(() => import('./pages/Transactions').then((m) => ({ default: m.TransactionsPage })));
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
const OfficePage = lazy(() => import('./office/OfficePage'));
const TeamPage = lazy(() => import('./pages/Team').then((m) => ({ default: m.TeamPage })));
const WorkflowPage = lazy(() => import('./pages/Team').then((m) => ({ default: m.WorkflowPage })));
const ActivityPage = lazy(() => import('./pages/Reports').then((m) => ({ default: m.ActivityPage })));
const AiReportPage = lazy(() => import('./pages/Reports').then((m) => ({ default: m.AiReportPage })));
const KpiPage = lazy(() => import('./pages/Reports').then((m) => ({ default: m.KpiPage })));
const MasterReportPage = lazy(() => import('./pages/Reports').then((m) => ({ default: m.MasterReportPage })));
const ReportsCenterPage = lazy(() => import('./pages/Reports').then((m) => ({ default: m.ReportsCenterPage })));
const StaffReportPage = lazy(() => import('./pages/Reports').then((m) => ({ default: m.StaffReportPage })));
const WeeklyReportPage = lazy(() => import('./pages/Reports').then((m) => ({ default: m.WeeklyReportPage })));
const AgentChatPage = lazy(() => import('./pages/AgentChat').then((m) => ({ default: m.AgentChatPage })));
const RentalSettingsPage = lazy(() => import('./pages/RentalSettings').then((m) => ({ default: m.RentalSettingsPage })));
const AuditPage = lazy(() => import('./pages/Settings').then((m) => ({ default: m.AuditPage })));
const ClientVersionsPage = lazy(() => import('./pages/Settings').then((m) => ({ default: m.ClientVersionsPage })));
const CustomFieldsPage = lazy(() => import('./pages/Settings').then((m) => ({ default: m.CustomFieldsPage })));
const DatabasePage = lazy(() => import('./pages/Settings').then((m) => ({ default: m.DatabasePage })));
const SystemHealthPage = lazy(() => import('./pages/SystemHealth'));
const MyAccountPage = lazy(() => import('./pages/Settings').then((m) => ({ default: m.MyAccountPage })));
const WebhooksPage = lazy(() => import('./pages/Settings').then((m) => ({ default: m.WebhooksPage })));
const ChatPage = lazy(() => import('./pages/Game').then((m) => ({ default: m.ChatPage })));
const FeedPage = lazy(() => import('./pages/Game').then((m) => ({ default: m.FeedPage })));
const GamePage = lazy(() => import('./pages/Game').then((m) => ({ default: m.GamePage })));
const SolutionsPage = lazy(() => import('./pages/Solutions').then((m) => ({ default: m.SolutionsPage })));
const ArchivePage = lazy(() => import('./pages/RealEstate').then((m) => ({ default: m.ArchivePage })));
const DevelopersPage = lazy(() => import('./pages/RealEstate').then((m) => ({ default: m.DevelopersPage })));
const ExternalSalesPage = lazy(() => import('./pages/RealEstate').then((m) => ({ default: m.ExternalSalesPage })));
const ListingsPage = lazy(() => import('./pages/RealEstate').then((m) => ({ default: m.ListingsPage })));
const MapPage = lazy(() => import('./pages/RealEstate').then((m) => ({ default: m.MapPage })));
const OffersPage = lazy(() => import('./pages/RealEstate').then((m) => ({ default: m.OffersPage })));
const OffplanPage = lazy(() => import('./pages/RealEstate').then((m) => ({ default: m.OffplanPage })));
const MarketDataPage = lazy(() => import('./pages/MarketData').then((m) => ({ default: m.MarketDataPage })));
const OffplanProjectPage = lazy(() => import('./components/OffplanCatalog').then((m) => ({ default: m.OffplanProjectPage })));
const OwnersPage = lazy(() => import('./pages/RealEstate').then((m) => ({ default: m.OwnersPage })));

const AR: Record<string, string> = {
  'buttons.logout': t('تسجيل الخروج'), 'buttons.refresh': t('تحديث'), 'buttons.show': t('عرض'),
  'pages.error.info': t('الصفحة دي مش موجودة'), 'pages.error.backHome': t('رجوع للرئيسية'), 'notifications.error': t('حصلت مشكلة'),
};

// كل شاشة: [اسم (نفس اسم الواجهة القديمة للصلاحيات)، مسار، عنوان، أيقونة، القسم، المكوّن]
type Page = [string, string, string, React.ReactNode, string | null, React.ReactNode];
const SharedProjects = lazy(() => import('./pages/SharedProjects'));
const PAGES: Page[] = [
  ['dashboard', '/', t('الرئيسية'), <DashboardOutlined />, null, <DashboardPage />],
  ['leads', '/leads', t('الليدز'), <TeamOutlined />, 'sec-sales', <LeadsList />],
  ['offers', '/offers', t('العروض'), <GiftOutlined />, 'sec-sales', <OffersPage />],
  ['lead-pool', '/lead-pool', t('أرشيف الليدز'), <InboxOutlined />, 'sec-sales', <LeadPoolPage />],
  ['distribute', '/distribute', t('توزيع الليدز'), <SendOutlined />, 'sec-sales', <DistributePage />],
  ['listings', '/listings', t('العقارات'), <HomeOutlined />, 'sec-props', <ListingsPage />],
  ['owners', '/owners', t('الملّاك'), <UsergroupAddOutlined />, 'sec-props', <OwnersPage />],
  ['shared-projects', '/shared-projects', t('المشاريع المشتركة'), <BankOutlined />, 'sec-props', <SharedProjects />],
  ['offplan', '/offplan', t('الأوف بلان'), <ApartmentOutlined />, 'sec-props', <OffplanPage />],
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
  ['virtual-office', '/office', t('المكتب الافتراضي'), <OfficeIcon />, 'sec-team', <OfficePage />],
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
  ['system-health', '/health', t('صحة النظام'), <HeartOutlined />, 'sec-settings', <SystemHealthPage />],
  ['client-versions', '/versions', t('نسخ الأجهزة'), <MobileOutlined />, 'sec-settings', <ClientVersionsPage />],
  ['audit', '/audit', t('سجل الأدمن'), <SafetyOutlined />, 'sec-settings', <AuditPage />],
  ['my-account', '/me', t('حسابي'), <IdcardOutlined />, null, <MyAccountPage />],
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

const paths = new Map(PAGES.map(([name, path]) => [name, path]));

function PageGate({ name, children }: { name: string; children: React.ReactNode }) {
  const { me, loading, reload } = useMe();
  const { hash } = useLocation();
  if (loading) return <Spin />;
  if (!me) return <Alert type="error" showIcon message={t('تعذر تحميل صلاحيات الحساب')}
    action={<Button onClick={reload}>{t('إعادة المحاولة')}</Button>} />;
  const destination = name === 'dashboard' && legacyDestination(hash, paths);
  if (destination) return <Navigate to={destination} replace />;
  if (!roleAllows(me, name)) return (
    <div data-access="denied" data-screen-denied={name} data-health={name === 'system-health' ? 'denied' : undefined}>
      <Alert type="warning" showIcon message={t('مش مسموح لحسابك بفتح الصفحة دي')} />
    </div>
  );
  return <div data-screen={name}>{children}</div>;
}

const Title = ({ collapsed }: { collapsed: boolean }) => (
  <div className="brand-title">
    {companyBrand.logo_url ? <img src={companyBrand.logo_url} alt="" /> : <span className="bq-mark bq-mark--property" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"><path d="M3 21h18M5 21V9l6-3v15m3 0V3l5 3v15M7 13h2m-2 4h2"/></svg></span>}
    {!collapsed && <span dir="auto" className="ws-brand">{companyBrand.company_name === 'BARQ360 Real Estate'
      ? <>BARQ360 <small>Real Estate</small></> : companyBrand.company_name}</span>}
  </div>
);

const WorkspaceSider = (props: React.ComponentProps<typeof ThemedSider>) => (
  <ThemedSider {...props} Title={Title} render={({ items }) => <>{items}</>} />
);

function Shell() {
  const { me, revision } = useMe();
  // الموبايل: الأزرار والخانات أطول سوا (لمسة أسهل، وزرار البحث على نفس طول الخانة)
  const mobile = Grid.useBreakpoint().md === false;
  const workspaceTheme = useWorkspaceTheme(mobile);
  const visible = useMemo(() => PAGES.filter(p => roleAllows(me, p[0])), [me]);
  // Preserve search state and notification polling across route changes.
  const WorkspaceHeader = useMemo(() => {
    const links = visible.map(([name,path,label]) => ({ name,path,label }));
    return function WorkspaceHeader() { return <Header pages={links} />; };
  }, [visible]);
  const { pathname } = useLocation();
  useWorkspaceEntrance(pathname);
  const page = visible.find(p => p[1] === pathname || (p[1] !== '/' && pathname.startsWith(p[1] + '/')));
  const section = SECTIONS.find(([key]) => key === page?.[4])?.[1];
  const resources = useMemo(() => {
    const res = ([name, path, label, icon, parent]: Page) => ({
      name, list: path, ...(name === 'leads' ? { show: '/leads/:id' } : {}), meta: { label, icon, ...(parent ? { parent } : {}) },
    });
    return [
      ...visible.filter((p) => p[0] === 'dashboard').map(res),
      ...SECTIONS.flatMap(([name, label, icon]) => {
        const kids = visible.filter((p) => p[4] === name);
        return kids.length ? [{ name, meta: { label, icon } }, ...kids.map(res)] : [];
      }),
      ...visible.filter((p) => p[0] === 'my-account').map(res),
    ];
  }, [visible]);

  return (
    <ConfigProvider
      csp={{ nonce: cspNonce }}
      direction={dir}
      locale={isEn ? enUS : arEG}
      renderEmpty={() => <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={t('مفيش بيانات لسه')} />}
      theme={workspaceTheme}
    >
      <AntdApp>
        <Refine key={revision}
          routerProvider={routerProvider}
          dataProvider={dataProvider}
          authProvider={authProvider}
          notificationProvider={useNotificationProvider}
          i18nProvider={{ translate: (key: string, _o?: any, def?: string) => AR[key] ?? def ?? key, changeLocale: async () => {}, getLocale: () => 'ar' }}
          options={{ syncWithLocation: true, disableTelemetry: true }}
          resources={resources}
        >
          <SectionContext.Provider value={{ icon: page?.[3], section }}>
            <Routes>
            <Route
              element={
                <Authenticated key="app" fallback={<CatchAllNavigate to="/login" />}>
                  <>
                  <a href="#workspace-main" className="ws-skip" onClick={e=>{
                    e.preventDefault();
                    document.getElementById('workspace-main')?.focus();
                  }}>{t('تخطَّ إلى المحتوى')}</a>
                  <ThemedLayout Title={Title}
                    Header={WorkspaceHeader}
                    Sider={WorkspaceSider}>
                    <div className="page-fade" id="workspace-main" tabIndex={-1}><AccessNotice /><Suspense fallback={<div style={{ padding: 48, textAlign: 'center' }}><Spin /></div>}><Outlet /></Suspense></div>
                    <BottomNav sections={SECTIONS} pages={me ? visible.map(([name, path, label, icon, section]) => ({ name, path, label, icon, section })) : []} />
                  </ThemedLayout>
                  </>
                </Authenticated>
              }
            >
              {PAGES.map(([name, path, , , , el]) => {
                const page = <PageGate name={name}>{el}</PageGate>;
                return path === '/' ? <Route key={name} index element={page} /> : <Route key={name} path={path} element={page} />;
              })}
              <Route path="/leads/:id" element={<PageGate name="leads"><LeadShow /></PageGate>} />
              <Route path="/notifications" element={<PageGate name="notifications"><NotificationsPage /></PageGate>} />
              <Route path="/offplan/:id" element={<PageGate name="offplan"><OffplanProjectPage /></PageGate>} />
              <Route path="*" element={<ErrorComponent />} />
            </Route>
            <Route element={<Authenticated key="auth" fallback={<Outlet />}><NavigateToResource resource="dashboard" /></Authenticated>}>
              <Route path="/login" element={<LoginPage />} />
            </Route>
            </Routes>
          </SectionContext.Provider>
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
