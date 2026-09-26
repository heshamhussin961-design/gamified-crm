import { t } from './i18n';
import { useMemo } from 'react';
import { Refine, Authenticated } from '@refinedev/core';
import { ThemedLayout, ThemedSider, ErrorComponent, useNotificationProvider } from '@refinedev/antd';
import routerProvider, { CatchAllNavigate, NavigateToResource } from '@refinedev/react-router';
import { BrowserRouter, Outlet, Route, Routes } from 'react-router';
import { App as AntdApp, ConfigProvider, Empty, theme } from 'antd';
import arEG from 'antd/locale/ar_EG';
import enUS from 'antd/locale/en_US';
import { dir, isEn } from './i18n';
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
import { DashboardPage } from './pages/Dashboard';
import { LeadsList } from './pages/LeadsList';
import { LeadShow } from './pages/LeadShow';
import { LeadPoolPage } from './pages/LeadPool';
import { DistributePage } from './pages/Distribute';
import { AccountsPage } from './pages/Accounts';
import { TransactionsPage } from './pages/Transactions';
import { AdsPage, CampaignsPage } from './pages/Marketing';
import { BotChatsPage, IntegrationsPage, JobAppsPage, WhatsAppPage } from './pages/WhatsApp';
import { AttendancePage, EmpReportPage, LeaderboardPage, PartnershipsPage, TargetsPage, TeamPage, WorkflowPage } from './pages/Team';
import {
  ActivityPage, AiReportPage, KpiPage, MasterReportPage, ReportsCenterPage, StaffReportPage, WeeklyReportPage,
} from './pages/Reports';
import { AgentChatPage } from './pages/AgentChat';
import { AuditPage, ClientVersionsPage, CustomFieldsPage, DatabasePage, MyAccountPage, WebhooksPage } from './pages/Settings';
import { ChatPage, FeedPage, GamePage } from './pages/Game';
import { SolutionsPage } from './pages/Solutions';
import { ArchivePage, DevelopersPage, ExternalSalesPage, ListingsPage, MapPage, OffersPage, OffplanPage, OwnersPage } from './pages/RealEstate';

const AR: Record<string, string> = {
  'buttons.logout': t('تسجيل الخروج'), 'buttons.refresh': t('تحديث'), 'buttons.show': t('عرض'),
  'pages.error.info': t('الصفحة دي مش موجودة'), 'pages.error.backHome': t('رجوع للرئيسية'), 'notifications.error': t('حصلت مشكلة'),
};

// كل شاشة: [اسم (نفس اسم الواجهة القديمة للصلاحيات)، مسار، عنوان، أيقونة، القسم، المكوّن]
type Page = [string, string, string, React.ReactNode, string | null, React.ReactNode];
const PAGES: Page[] = [
  ['dashboard', '/', t('الرئيسية'), <DashboardOutlined />, null, <DashboardPage />],
  ['leads', '/leads', t('الليدز'), <TeamOutlined />, 'sec-sales', <LeadsList />],
  ['offers', '/offers', t('العروض'), <GiftOutlined />, 'sec-sales', <OffersPage />],
  ['lead-pool', '/lead-pool', t('أرشيف الليدز'), <InboxOutlined />, 'sec-sales', <LeadPoolPage />],
  ['distribute', '/distribute', t('توزيع الليدز'), <SendOutlined />, 'sec-sales', <DistributePage />],
  ['listings', '/listings', t('العقارات'), <HomeOutlined />, 'sec-props', <ListingsPage />],
  ['owners', '/owners', t('الملّاك'), <UsergroupAddOutlined />, 'sec-props', <OwnersPage />],
  ['offplan', '/offplan', t('المشاريع'), <ApartmentOutlined />, 'sec-props', <OffplanPage />],
  ['developers', '/developers', t('دليل المطورين'), <BankOutlined />, 'sec-props', <DevelopersPage />],
  ['external-sales', '/external-sales', t('سيلز خارجي'), <ShopOutlined />, 'sec-props', <ExternalSalesPage />],
  ['map', '/map-view', t('الخريطة'), <EnvironmentOutlined />, 'sec-props', <MapPage />],
  ['archive', '/archive', t('الأرشيف'), <FolderOpenOutlined />, 'sec-props', <ArchivePage />],
  ['accounts', '/accounts', t('لوحة الحسابات'), <WalletOutlined />, 'sec-money', <AccountsPage />],
  ['transactions', '/deals', t('الصفقات والعقود'), <DollarOutlined />, 'sec-money', <TransactionsPage />],
  ['ads', '/ads', t('الإعلانات'), <NotificationOutlined />, 'sec-marketing', <AdsPage />],
  ['campaigns', '/campaigns', t('الحملات'), <FolderOutlined />, 'sec-marketing', <CampaignsPage />],
  ['whatsapp', '/whatsapp', t('واتساب'), <WhatsAppOutlined />, 'sec-wa', <WhatsAppPage />],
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
  ['agent-chat', '/agent', t('صائب (المساعد)'), <ThunderboltOutlined />, 'sec-reports', <AgentChatPage />],
  ['solutions', '/departments', t('الأقسام'), <AppstoreOutlined />, 'sec-reports', <SolutionsPage />],
  ['activity', '/activity', t('سجل النشاط'), <HistoryOutlined />, 'sec-reports', <ActivityPage />],
  ['customfields', '/custom-fields', t('حقول مخصصة'), <SlidersOutlined />, 'sec-settings', <CustomFieldsPage />],
  ['webhooks', '/webhooks', t('وصلات الربط'), <LinkOutlined />, 'sec-settings', <WebhooksPage />],
  ['database', '/database', t('قاعدة البيانات'), <DatabaseOutlined />, 'sec-settings', <DatabasePage />],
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

// شاشات جديدة مش في قايمة الصلاحيات القديمة — بتاخد صلاحية أقرب شاشة ليها
const ALIAS: Record<string, string> = { targets: 'team' };

const Title = ({ collapsed }: { collapsed: boolean }) => (
  <div className="brand-title">
    <img src={`${import.meta.env.BASE_URL}logo.png`} alt="" />
    {!collapsed && <span>{t('الصائب CRM')}</span>}
  </div>
);

function Shell() {
  const { me } = useMe();
  const { mode } = useThemeMode();
  const visible = PAGES.filter((p) => !me || roleAllows(me, ALIAS[p[0]] || p[0]));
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
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [me?.role, me?.perms?.marketing]);

  return (
    <ConfigProvider
      direction={dir}
      locale={isEn ? enUS : arEG}
      renderEmpty={() => <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={t('مفيش بيانات لسه')} />}
      theme={{
        algorithm: mode === 'dark' ? theme.darkAlgorithm : theme.defaultAlgorithm,
        token: {
          colorPrimary: '#2563EB',
          ...(mode === 'dark' ? { colorBgBase: '#0A0F1F', colorBgContainer: '#0F172A' } : { colorBgLayout: '#F1F5F9' }),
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
                    <div className="page-fade"><Outlet /></div>
                    <BottomNav pages={visible.map(([name, path]) => ({ name, path }))} />
                  </ThemedLayout>
                </Authenticated>
              }
            >
              {PAGES.map(([name, path, , , , el]) => (path === '/' ? <Route key={name} index element={el} /> : <Route key={name} path={path} element={el} />))}
              <Route path="/leads/:id" element={<LeadShow />} />
              <Route path="*" element={<ErrorComponent />} />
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
