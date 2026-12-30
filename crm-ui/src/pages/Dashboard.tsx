import { CoastScene } from '../CoastScene';
import { DashboardHeading, DashboardMetric, readLeadReport } from '../DashboardParts';
import { isEn, t } from '../i18n';
import { lazy, Suspense, useMemo, useState } from 'react';
import { Avatar, Badge, Button, Empty, List, Progress, Segmented, Skeleton, Space, Tag, Typography, theme } from 'antd';
import { Link } from 'react-router';
import { HomeOutlined, ApartmentOutlined, EnvironmentOutlined, TeamOutlined, FileDoneOutlined, ClusterOutlined, ThunderboltOutlined, MessageOutlined, PhoneOutlined, TableOutlined } from '@ant-design/icons';
import { ProCard } from '@ant-design/pro-components';
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import dayjs from 'dayjs';
import { SOURCE, STATUS } from '../api';
import { ago, money, POLL, useApi } from '../hooks';
import { isManager, roleAllows, useMe } from '../me';
import { ROLE } from '../labels';
import './propertyHome.css';

const COLORS = ['var(--ws-blue)', 'var(--ws-aqua, #11817e)', 'var(--ws-violet, #8861d3)', 'var(--ws-amber, #c58125)', '#5898c3', '#b96794', '#84954b', '#7589a2'];
const axis = { fill: 'var(--ws-muted)', fontSize: 12 };
const formatAxis = new Intl.NumberFormat('en', { notation: 'compact', maximumFractionDigits: 1 });
const tip = { background: 'var(--ws-surface)', color: 'var(--ws-ink)', border: '1px solid var(--ws-rule)', borderRadius: 12 };
const chartTip = { contentStyle: tip, itemStyle: { color: 'var(--ws-ink)' }, isAnimationActive: false };
const axisStyle = { tick: axis, axisLine: false, tickLine: false, tickMargin: 7 };
const plotGrid = <CartesianGrid vertical={false} strokeDasharray="3 5" stroke="var(--ws-rule)" />;

function PropertyHeader({items, subtitle}: {items: {label: string; value?: number | null}[]; subtitle: string}) {
  const { me } = useMe();
  const links = [
    { view:'listings', path:'/listings', label:t('الوحدات العقارية'), icon:HomeOutlined },
    { view:'dashboard', path:'/shared-projects', label:t('المشاريع المشتركة'), icon:ApartmentOutlined },
    { view:'offplan', path:'/offplan', label:t('الأوف بلان'), icon:ApartmentOutlined },
    { view:'map', path:'/map-view', label:t('خريطة العقارات'), icon:EnvironmentOutlined },
    { view:'leads', path:'/leads', label:t('الليدز'), icon:TeamOutlined },
    { view:'transactions', path:'/deals', label:t('الصفقات والعقود'), icon:FileDoneOutlined },
    { view:'team', path:'/office', label:t('المكتب الافتراضي'), icon:ClusterOutlined },
    { view:'accounts', path:'/accounts', label:t('لوحة الحسابات'), icon:FileDoneOutlined, accountantOnly:true },
  ].filter(({view,accountantOnly}) => roleAllows(me, view) && (!accountantOnly || me?.role==='accountant') && (view !== 'team' || isManager(me)));
  return <div className="property-hero">
    <div className="property-day">
      <div className="property-eyebrow">{t('مكتب الوساطة العقارية')}</div>
      <DashboardHeading title={t('أهلاً {0}', me?.full_name || '')} subtitle={subtitle} items={items}/>
      <CoastScene/>
    </div>
    {!!links.length && <nav className="property-links" aria-label={t('اختصارات المكتب العقاري')}>
      {links.map(({path, label, icon: Icon}) => <Link key={path} to={path}><Icon aria-hidden="true"/>{label}</Link>)}
    </nav>}
  </div>;
}

function PlotLabels({moneyTab, dealLabel}: {moneyTab: boolean; dealLabel:string}) {
  const labels = moneyTab ? [t('الإيرادات'), t('المصروفات')] : [t('ليدز'), dealLabel];
  return <div className="property-legend">
    {labels.map((label, i) => <span key={label}><i style={{background: COLORS[moneyTab ? (i ? 3 : 1) : i]}}/>{label}</span>)}
    <small>{moneyTab ? t('شهريًا') : t('حسب تاريخ إنشاء الليد')}</small>
  </div>;
}

const pct = (cur?: number, prev?: number) => (cur != null && prev ? Math.round(((cur - prev) / prev) * 100) : null);

function Trend({ cur, prev }: { cur?: number; prev?: number }) {
  const d = pct(cur, prev);
  if (d == null) return null;
  return (
    <span className={d>=0?'trend-up':'trend-down'}>
      <bdi dir="ltr">{d > 0 ? '+' : ''}{d}%</bdi> <Typography.Text type="secondary">{t('عن الفترة اللي فاتت')}</Typography.Text>
    </span>
  );
}

function Mini({ data, k, color }: { data: any[]; k: string; color: string }) {
  // These decorative traces share the values of the accessible chart below.
  // A tiny SVG avoids one responsive chart observer per metric.
  const values = data.map(d => d[k]);
  if (values.length < 2 || !values.every(Number.isFinite)) return null;
  const floor = Math.min(0, ...values);
  const range = Math.max(...values) - floor;
  if (!range) return null;
  const line = values.map((value, i) => `${200*i/(values.length-1)},${32-28*(value-floor)/range}`).join(' ');
  return (
    <svg className="property-mini" aria-hidden="true" focusable="false" viewBox="0 0 200 34" preserveAspectRatio="none">
      <polygon points={`0,34 ${line} 200,34`} fill={color} fillOpacity=".10"/>
      <polyline pathLength="1" points={line} stroke={color} strokeWidth="1.8" vectorEffect="non-scaling-stroke" strokeLinejoin="round" fill="none"/>
    </svg>
  );
}

function PlotNumbers({ rows, columns, currency=false }: {
  rows:{day:string; [key:string]:string|number}[]; columns:string[]; currency?:boolean;
}) {
  return <details className="property-values">
    <summary><TableOutlined aria-hidden="true"/>{t('عرض الأرقام')}</summary>
    <div>
      <table>
        <thead><tr><th scope="col">{t('الفترة')}</th>{columns.map(key=><th key={key} scope="col">{key}</th>)}</tr></thead>
        <tbody>{rows.map(row=><tr key={row.day}><th scope="row"><bdi>{row.day}</bdi></th>
          {columns.map(key=><td key={key}><bdi>{currency ? money(row[key]) : row[key]}</bdi></td>)}
        </tr>)}</tbody>
      </table>
    </div>
  </details>;
}

function todayList(data: any) {
  const categories = [['urgent',t('متابعات عاجلة')],['untouched',t('بدون تواصل')],['stale',t('متابعة متأخرة')]];
  const seen = new Set();
  const rows = [];
  for (const [bucket, label] of categories) {
    for (const lead of data?.[bucket] ?? []) {
      if (!lead.id || seen.has(lead.id)) continue;
      seen.add(lead.id);
      rows.push({...lead, label, bucket});
    }
  }
  return rows;
}

function TodoCard({ todo, title }: { todo: any[]; title: string }) {
  return (
    <ProCard title={<span>{title} <span className="property-count">{todo.length}</span></span>} headerBordered bodyStyle={{ maxHeight: 420, overflowY: 'auto', paddingBlock: 4 }}>
      {!todo.length ? <Empty description={t('لا توجد متابعات متأخرة')} image={Empty.PRESENTED_IMAGE_SIMPLE} /> : (
        <List className="property-tasks" rowKey="id" dataSource={todo} renderItem={(l: any) => {
          const raw = String(l.phone || '').replace(/[\s()-]/g,'');
          const ph = /^\+?[0-9]{7,15}$/.test(raw) ? raw.replace(/^\+/,'') : '';
          const name = l.name || l.phone || t('افتح الليد');
          return (
            <List.Item actions={ph ? [
              <Button key="w" size="large" type="text" icon={<MessageOutlined style={{color: COLORS[1]}} />} href={`https://wa.me/${ph}`} target="_blank" rel="noopener noreferrer" aria-label={`WhatsApp · ${name}`} />,
              <Button key="c" size="large" type="text" icon={<PhoneOutlined />} href={`tel:+${ph}`} aria-label={`${t('اتصال')} · ${name}`} />,
            ] : []}>
              <List.Item.Meta title={<Link className="overview-lead" to={`/leads/${encodeURIComponent(l.id)}`}><bdi>{name}</bdi></Link>}
                description={<span className="property-task-meta" data-bucket={l.bucket}>
                  <Tag color={STATUS[l.status]?.color}>{STATUS[l.status]?.label || l.status}</Tag>
                  <span>{l.label}</span>
                </span>} />
            </List.Item>
          );
        }} />
      )}
    </ProCard>
  );
}

function LoadIssue({retry}:{retry:()=>unknown}) {
  return <div className="overview-retry" role="alert">
    {t('تعذر عرض البيانات')} <Button size="small" onClick={()=>retry()}>{t('حاول مرة تانية')}</Button>
  </div>;
}

function FeedCard() {
  const feed = useApi<any>('/api/feed?limit=10', [], { poll: POLL, live: ['feed'] });
  return (
    <ProCard title={t('آخر النشاط')} headerBordered bodyStyle={{ maxHeight: 420, overflowY: 'auto', paddingBlock: 4 }}>
      {feed.error ? <LoadIssue retry={feed.reload}/> :
      <List loading={feed.loading} size="small" dataSource={feed.data?.events || []} locale={{ emptyText: t('لسه مفيش نشاط') }} renderItem={(e: any) => (
        <List.Item><List.Item.Meta avatar={<span className="overview-event" aria-hidden="true">{e.icon || <ThunderboltOutlined/>}</span>} title={e.title || e.message} description={ago(e.created_at)} /></List.Item>
      )} />}
    </ProCard>
  );
}

const FinancialDashboard = lazy(() => import('./Accounts').then((m) => ({ default: m.AccountsPage })));

export function DashboardPage() {
  const { me } = useMe();
  dayjs.locale(isEn ? 'en' : 'ar');
  if (!me) return <Skeleton active />;
  if (me.role === 'accountant') {
    return <Suspense fallback={<Skeleton active />}><FinancialDashboard /></Suspense>;
  }
  return isManager(me) ? <ManagerDashboard /> : <AgentDashboard />;
}

// The report dates are ISO calendar days. Comparing the keys avoids per-row date
// parsing, and keeps the two 30-day cohorts equal through midnight and DST.
function leadSummary(report: Parameters<typeof readLeadReport>[0], today: string) {
  const rows = readLeadReport(report);
  if (!rows) return null;
  const anchor = dayjs(today);
  const first = anchor.subtract(29, 'day').format('YYYY-MM-DD');
  const previous = anchor.subtract(59, 'day').format('YYYY-MM-DD');
  const days: Record<string, { l: number; w: number }> = {};
  for (let i = 29; i >= 0; i--) days[anchor.subtract(i, 'day').format('YYYY-MM-DD')] = { l: 0, w: 0 };
  let cur = 0, prev = 0, wonCur = 0, wonPrev = 0;
  const bySource: Record<string, number> = Object.create(null), byAgent: Record<string, number> = Object.create(null);
  for (const {date, won, source, agent} of rows) {
    if (date > today || date < previous) continue;
    if (date < first) {
      prev++;
      if (won) wonPrev++;
      continue;
    }
    cur++;
    days[date].l++;
    if (won) {
      wonCur++;
      days[date].w++;
    }
    const sn = Object.prototype.hasOwnProperty.call(SOURCE, source) ? SOURCE[source] : source ? t(source) : t('غير محدد');
    bySource[sn] = (bySource[sn] || 0) + 1;
    if (agent) byAgent[agent] = (byAgent[agent] || 0) + 1;
  }
  const ranked = (group: Record<string, number>) => Object.entries(group).map(([name, value]) => ({ name, value })).sort((a,b) => b.value-a.value);
  return {
    daily: Object.entries(days).map(([k,v]) => ({day:dayjs(k).format('D/M'), [t('ليدز')]:v.l, [t('ليدز تحوّلت لصفقات')]:v.w})),
    cur, prev, wonCur, wonPrev, todayN: days[today].l,
    sources: ranked(bySource), agents: ranked(byAgent).slice(0,7),
  };
}

type AccountMonth = {month:string; revenue:number; paid_revenue?:number; expenses:number};
function financeSummary(rows: AccountMonth[] | undefined, today: string) {
  // The service omits inactive months. A gap must not shift old revenue
  // into this month or compare two unrelated months.
  if (!Array.isArray(rows)) return null;
  const month = today.slice(0,7);
  const previous = dayjs(today).subtract(1,'month').format('YYYY-MM');
  const history = rows.filter(row=>/^\d{4}-(0[1-9]|1[0-2])$/.test(row.month) && row.month<=month)
    .sort((a,b)=>a.month.localeCompare(b.month)).slice(-6)
    .map(row=>({...row,revenue:row.paid_revenue ?? row.revenue}));
  return {
    current: history.find(m=>m.month===month)?.revenue,
    previous: history.find(m=>m.month===previous)?.revenue,
    monthly: history.map(m => ({day:m.month, [t('الإيرادات')]:m.revenue,[t('المصروفات')]:m.expenses})),
  };
}
type SalesOverview = {
  period_start: string; period_end: string; today: number; leads: number; deals: number;
  previous_leads: number; previous_deals: number; conversion_rate: number;
  daily: { day: string; leads: number; deals: number }[];
  sources: { name: string; value: number }[];
  agents: { name: string; value: number }[];
};


function ManagerDashboard() {
  const { token } = theme.useToken();
  const { me } = useMe();
  const stats = useApi<any>('/api/admin/dashboard/stats', [], { poll: POLL, live: ['leads'] });
  const sales: SalesOverview | undefined = stats.data?.sales;
  const rep = useApi<any>(stats.data && !sales ? '/api/reports/section/leads?days=60' : null, [], { poll: POLL * 4 });
  const showFinance = roleAllows(me,'accounts') && me?.perms?.accounts !== false;
  const acc = useApi<{monthly: AccountMonth[]}>(showFinance ? '/api/accounts/overview' : null, [], {poll:POLL*4});
  const today = useApi<any>('/api/me/today', [], { poll: POLL, live: ['leads'] });
  const online = useApi<any>('/api/admin/online-users', [], { poll: POLL });
  const [selectedTab, setTab] = useState<'leads' | 'money'>('leads');
  const date = sales?.period_end || dayjs().format('YYYY-MM-DD');
  const dealLabel = sales ? t('صفقات') : t('ليدز تحوّلت لصفقات');
  const s = useMemo(() => {
    if (!sales) return leadSummary(rep.data, date);
    return {
      cur:sales.leads, prev:sales.previous_leads, todayN:sales.today,
      wonCur:sales.deals, wonPrev:sales.previous_deals, agents:sales.agents,
      daily:sales.daily.map(row=>({day:dayjs(row.day).format('D/M'), [t('ليدز')]:row.leads, [dealLabel]:row.deals})),
      sources:sales.sources.map(row=>({...row, name:typeof SOURCE[row.name] === 'string' ? SOURCE[row.name] : row.name})),
    };
  }, [rep.data, date, sales, dealLabel]);
  const finance = useMemo(() => showFinance ? financeSummary(acc.data?.monthly,date) : null, [showFinance,acc.data,date]);
  const monthly = finance?.monthly || [];
  const tab = monthly.length ? selectedTab : 'leads';
  const funnel: any[] = stats.data?.funnel || [];
  const maxF = Math.max(1, ...funnel.map((f) => f.count));
  const todo = todayList(today.data);
  const conv = sales ? sales.conversion_rate : s?.cur ? Math.round((s.wonCur / s.cur) * 1000) / 10 : undefined;
  const onlineFailed = !!(online.error || online.data?.error);
  const onlineCount = onlineFailed ? undefined : online.data?.active_count;
  const reportLoading = !stats.error && !sales && !rep.error && !rep.data;
  const sources = s?.sources ?? [];

  return (
    <section className="ws-dashboard property-home">
      <PropertyHeader
        subtitle={dayjs(date).locale(isEn?'en':'ar').format('dddd D MMMM YYYY')}
        items={[
          {label:t('ليدز النهاردة'),value:s?.todayN},
          {label:t('مطلوب متابعة'),value:today.data ? todo.length : undefined},
          {label:t('متصلون الآن'),value:onlineCount},
        ]}/>
      <div className="overview-body">
        {showFinance && (acc.error || (acc.data && !finance)) && <LoadIssue retry={acc.reload}/>}
        {!s && !reportLoading && <LoadIssue retry={stats.error ? stats.reload : rep.reload}/>}
        <div className="overview-grid">
          <DashboardMetric kind="leads" name={t('ليدز جديدة · 30 يوم')} value={s?.cur}>
            <Trend cur={s?.cur} prev={s?.prev}/>
            {!!s?.cur && <Mini data={s.daily} k={t('ليدز')} color={COLORS[0]}/>}
          </DashboardMetric>
          <DashboardMetric kind="won" name={dealLabel} value={s?.wonCur}>
            <Trend cur={s?.wonCur} prev={s?.wonPrev}/>
            {s && !s.wonPrev && <Typography.Text type="secondary">{t('آخر 30 يوم')}</Typography.Text>}
            {!!s?.wonCur && <Mini data={s.daily} k={dealLabel} color={COLORS[1]}/>}
          </DashboardMetric>
          {showFinance && <DashboardMetric kind="revenue" name={t('إيرادات الشهر')}
            value={money(finance?.current)}>
            <Trend cur={finance?.current} prev={finance?.previous}/>
            {finance && finance.current==null && <Typography.Text type="secondary">{t('لا توجد بيانات لهذه الفترة')}</Typography.Text>}
            {finance?.current!=null && <Mini data={monthly} k={t('الإيرادات')} color={COLORS[3]}/>}
          </DashboardMetric>}
          <DashboardMetric kind="conversion" name={t('نسبة التحويل')} value={conv!=null ? conv+'%' : undefined}>
            {stats.data?.pool_count!=null && <Typography.Text type="secondary">{t('{0} مستنيين توزيع',stats.data.pool_count)}</Typography.Text>}
            {conv!=null && <Progress aria-label={t('نسبة التحويل')} percent={conv} showInfo={false} strokeColor={COLORS[2]}/>}
          </DashboardMetric>
        </div>
        <div className="overview-pair">
          {today.error ? <LoadIssue retry={today.reload}/> : !today.data ? <Skeleton active/> : <TodoCard todo={todo} title={t('متابعات اليوم')}/>}
          <FeedCard/>
        </div>

        <div className="overview-pair overview-charts">
          <ProCard headerBordered title={
            monthly.length ? <Segmented className="overview-tabs" value={tab} onChange={(v) => setTab(v==='money'?'money':'leads')} options={[{label:t('الليدز والصفقات'),value:'leads'},{label:t('الإيرادات والمصروفات'),value:'money'}]} /> : t('الليدز والصفقات')
          }>
            <PlotLabels dealLabel={dealLabel} moneyTab={tab==='money'}/>
            {tab==='leads' && !s?.cur ? (reportLoading ? <Skeleton active/> : <Empty description={s ? t('مفيش ليدز الفترة دي') : t('تعذر عرض البيانات')}/>) : tab === 'leads' ? (
              <ResponsiveContainer width="100%" height={280}>
                <AreaChart data={s?.daily || []}>
                  <defs><linearGradient id="propertyDailyFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor={COLORS[0]} stopOpacity={0.22} /><stop offset="100%" stopColor={COLORS[0]} stopOpacity={0} /></linearGradient></defs>
                  {plotGrid}
                  <XAxis dataKey="day" reversed={!isEn} {...axisStyle} /><YAxis orientation={isEn ? 'left' : 'right'} allowDecimals={false} {...axisStyle} />
                  <Tooltip {...chartTip} />
                  <Area type="monotone" dataKey={t('ليدز')} stroke={COLORS[0]} isAnimationActive={false} fill="url(#propertyDailyFill)" strokeWidth={2} />
                  <Area type="monotone" dataKey={dealLabel} strokeDasharray="5 4" stroke={COLORS[1]} fill={COLORS[1]} fillOpacity={0.1} isAnimationActive={false} strokeWidth={2} />
                </AreaChart>
              </ResponsiveContainer>
            ) : (
              <ResponsiveContainer width="100%" height={280}>
                <BarChart data={monthly}>
                  {plotGrid}
                  <XAxis dataKey="day" reversed={!isEn} {...axisStyle} /><YAxis orientation={isEn ? 'left' : 'right'} tickFormatter={v=>formatAxis.format(v)} {...axisStyle} />
                  <Tooltip formatter={(v: any) => money(v)} {...chartTip} />
                  <Bar dataKey={t('الإيرادات')} fill={COLORS[1]} isAnimationActive={false} maxBarSize={32} radius={[6, 6, 0, 0]} />
                  <Bar dataKey={t('المصروفات')} fill={COLORS[3]} isAnimationActive={false} maxBarSize={32} radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
            {tab==='money' ? <PlotNumbers rows={monthly} columns={[t('الإيرادات'),t('المصروفات')]} currency/>
              : !!s?.cur && <PlotNumbers rows={s.daily} columns={[t('ليدز'),dealLabel]}/>}
          </ProCard>
          <ProCard title={t('ترتيب الوسطاء حسب الليدز')}>
            {!s ? (reportLoading ? <Skeleton active/> : <Empty description={t('تعذر عرض البيانات')}/>) : !s.agents.length ? <Empty description={t('لا توجد بيانات لهذه الفترة')} image={Empty.PRESENTED_IMAGE_SIMPLE} /> : (
              <List size="small" split={false} dataSource={s.agents} renderItem={(a: any, i) => (
                <List.Item>
                  <Space><Avatar size={22} style={{ background: i < 3 ? 'var(--ws-tint)' : token.colorFillSecondary, color: i < 3 ? COLORS[0] : token.colorText, fontSize: 12 }}>{i + 1}</Avatar>{a.name}</Space>
                  <b>{a.value}</b>
                </List.Item>
              )} />
            )}
          </ProCard>
        </div>

        <div className="overview-trio">
          <ProCard title={t('مصادر العملاء المحتملين')} headerBordered>
            {!s ? (reportLoading ? <Skeleton active/> : <Empty description={t('تعذر عرض البيانات')}/>) : !sources.length ? <Empty description={t('مفيش ليدز الفترة دي')} /> : (
              <>
                <div className="property-source-chart">
                <ResponsiveContainer width="100%" height={190}>
                  <PieChart>
                    <Pie isAnimationActive={false} data={sources} dataKey="value" nameKey="name" innerRadius={64} outerRadius={81} stroke="var(--ws-surface)" paddingAngle={sources.length > 1 && sources.length <= 10 ? 2 : 0}>
                      {sources.map((source, i) => <Cell key={source.name} fill={COLORS[i % COLORS.length]} />)}
                    </Pie>
                    <Tooltip {...chartTip} />
                  </PieChart>
                </ResponsiveContainer>
                <span className="property-total"><b>{s.cur.toLocaleString('en-US')}</b>{t('ليدز')}</span>
                </div>
                <div className="property-sources">
                {sources.map((x, i) => (
                  <div key={x.name} className="property-source">
                    <span><Badge color={COLORS[i % COLORS.length]} /> {x.name}</span>
                    <span>{x.value} <Typography.Text type="secondary">· {Math.round((x.value / s.cur) * 100)}%</Typography.Text></span>
                  </div>
                ))}
                </div>
              </>
            )}
          </ProCard>
          <ProCard title={t('مراحل البيع')} headerBordered>
            {!stats.data ? (stats.error ? <LoadIssue retry={stats.reload}/> : <Skeleton active/>) : !funnel.length ? <Empty description={t('لا توجد بيانات لهذه الفترة')}/> : <>
              <span className="property-note">{t('الليدز المسندة')}</span>
              {funnel.map((f, i) => (
              <div key={f.status} className="property-funnel">
                <span>{STATUS[f.status]?.label || f.status}</span>
                <Progress aria-label={STATUS[f.status]?.label || f.status} aria-valuetext={String(f.count)} percent={Math.round((f.count / maxF) * 100)} showInfo={false} strokeColor={COLORS[i % COLORS.length]} />
                <b style={{ textAlign: 'end' }}>{f.count}</b>
              </div>
              ))}
            </>}
          </ProCard>
          <ProCard title={<span>{t('أونلاين دلوقتي')} <span className="property-count">{onlineCount ?? '—'}</span></span>} headerBordered bodyStyle={{ maxHeight: 330, overflowY: 'auto' }}>
            {onlineFailed ? <LoadIssue retry={online.reload}/> : <>
            <span className="property-note">{t('آخر 5 دقائق')}</span>
            <List loading={online.loading} size="small" dataSource={online.data?.users || []} locale={{ emptyText: t('مفيش حد') }} renderItem={(u: any) => (
              <List.Item>
                <List.Item.Meta avatar={<Badge dot color={(u.is_active ?? u.minutes_ago < 2) ? 'green' : 'gray'}><Avatar src={u.avatar_url} style={{ background: u.avatar_color }}>{u.full_name?.[0]}</Avatar></Badge>}
                  title={u.full_name} description={t('{0} · {1}', ROLE[u.role] || u.role, u.minutes_ago <= 1 ? t('دلوقتي') : ago(u.last_seen_at))} />
              </List.Item>
            )} /></>}
          </ProCard>
        </div>
      </div>
    </section>
  );
}

function activitySeries(daily: Record<string, number | {actions?:number; total?:number}> = {}) {
  return Object.keys(daily).sort().flatMap(key => {
    const day = daily[key];
    const actions = typeof day === 'number' ? day : (day?.actions ?? day?.total);
    if (actions==null || !Number.isFinite(actions) || !dayjs(key).isValid()) return [];
    return [{day: dayjs(key).format('D/M'), [t('نشاط')]: actions}];
  });
}

function AgentDashboard() {
  const { me } = useMe();
  const sum = useApi<any>('/api/me/summary', [], { poll: POLL, live: ['leads'] });
  const st = useApi<any>('/api/me/stats?days=30');
  const canFollow = roleAllows(me, 'leads');
  const today = useApi<any>(canFollow ? '/api/me/today' : null, [], { poll: POLL, live: ['leads'] });
  const s = st.data?.stats || {};
  const todo = todayList(today.data);
  const daily = activitySeries(s.daily_breakdown);
  return (
    <section className="ws-dashboard property-home">
      <PropertyHeader
        subtitle={t('المستوى {0} · {1} نقطة',sum.data?.me?.level ?? me?.level ?? '—',sum.data?.me?.total_xp ?? me?.total_xp ?? '—')}
        items={canFollow ? [{label:t('مطلوب متابعة'),value:today.data ? todo.length : undefined}] : []}/>
      <div className="overview-body">
        {sum.error && <LoadIssue retry={sum.reload}/>}
        {st.error && <LoadIssue retry={st.reload}/>}
        <div className="overview-grid">
          <DashboardMetric kind="leads" name={t('ليدزي')} value={sum.data?.total_leads}/>
          <DashboardMetric kind="won" name={t('صفقاتي')} value={sum.data?.won}/>
          <DashboardMetric kind="calls" name={t('مكالمات · 30 يوم')} value={s.calls_made}/>
          <DashboardMetric kind="messages" name={t('رسائل · 30 يوم')} value={s.messages_sent}/>
        </div>
        <div className="overview-pair">
          {canFollow && (today.error ? <LoadIssue retry={today.reload}/> : !today.data ? <Skeleton active/> : <TodoCard todo={todo} title={t('متابعات اليوم')}/>)}
          <ProCard title={t('نشاطك آخر {0} يوم', 30)} headerBordered>
            {!daily.length ? (st.loading ? <Skeleton active/> : <Empty description={st.error ? t('تعذر عرض البيانات') : t('لسه مفيش نشاط')}/>) : (
              <>
              <ResponsiveContainer width="100%" height={270}>
                <BarChart data={daily}>{plotGrid}<XAxis dataKey="day" reversed={!isEn} {...axisStyle} /><YAxis orientation={isEn ? 'left' : 'right'} allowDecimals={false} {...axisStyle} /><Tooltip {...chartTip} />
                  <Bar dataKey={t('نشاط')} fill={COLORS[0]} isAnimationActive={false} maxBarSize={34} radius={[6,6,0,0]} /></BarChart>
              </ResponsiveContainer>
              <PlotNumbers rows={daily} columns={[t('نشاط')]}/>
              </>
            )}
          </ProCard>
        </div>
      </div>
    </section>
  );
}
