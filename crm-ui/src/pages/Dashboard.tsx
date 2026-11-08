import { isEn, t } from '../i18n';
import { useMemo, useState } from 'react';
import { Avatar, Badge, Button, Grid, Empty, List, Progress, Segmented, Skeleton, Space, Tag, Typography, theme } from 'antd';
import { ArrowDownOutlined, ArrowUpOutlined, MessageOutlined, PhoneOutlined } from '@ant-design/icons';
import { PageContainer, ProCard, StatisticCard } from '@ant-design/pro-components';
import { useNavigation } from '@refinedev/core';
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import dayjs from 'dayjs';
import { SOURCE, STATUS } from '../api';
import { ago, money, POLL, useApi } from '../hooks';
import { isManager, useMe } from '../me';
import { ROLE } from '../labels';

/*
 * الداشبورد على قالب Ant Design Pro (ant-design/ant-design-pro — صفحتين Analysis + Workplace):
 * فوق: ترحيب + أرقام سريعة (Workplace header) · صف ٤ كروت إحصائيات بترند (IntroduceRow)
 * · كارت الرسم بتبويبات + ترتيب (SalesCard) · توزيع المصادر (ProportionSales) · المطلوب + النشاط (Workplace).
 */

const COLORS = ['#2563EB', '#7C3AED', '#22C55E', '#F97316', '#06B6D4', '#EAB308', '#EF4444', '#64748B'];
const pct = (cur?: number, prev?: number) => (cur != null && prev ? Math.round(((cur - prev) / prev) * 100) : null);

function Trend({ cur, prev }: { cur?: number; prev?: number }) {
  const d = pct(cur, prev);
  if (d == null) return <Typography.Text type="secondary">—</Typography.Text>;
  // ألوان الترند في pro-components صيني (طالع = أحمر) — هنا طالع = أخضر
  return (
    <span style={{ color: d >= 0 ? '#22C55E' : '#EF4444', fontSize: 13 }}>
      {d >= 0 ? <ArrowUpOutlined /> : <ArrowDownOutlined />} {Math.abs(d)}% <Typography.Text type="secondary">{t('عن الفترة اللي فاتت')}</Typography.Text>
    </span>
  );
}

function KDiv() { return Grid.useBreakpoint().lg ? <StatisticCard.Divider type="vertical" /> : <StatisticCard.Divider type="horizontal" />; }

function Mini({ data, k, color }: { data: any[]; k: string; color: string }) {
  return (
    <ResponsiveContainer width="100%" height={46}>
      <AreaChart data={data} margin={{ top: 4, bottom: 0, left: 0, right: 0 }}>
        <Area type="monotone" dataKey={k} stroke={color} fill={color + '33'} strokeWidth={2} isAnimationActive={false} />
      </AreaChart>
    </ResponsiveContainer>
  );
}

/** «اعمل دلوقتي» — قايمة العملاء اللي محتاجين حركة، وجنب كل واحد واتساب واتصال (Workplace → المهام). */
function TodoCard({ todo, title }: { todo: any[]; title: string }) {
  const { show } = useNavigation();
  return (
    <ProCard title={<span>{title} <Badge count={todo.length} style={{ marginInlineStart: 6 }} /></span>} headerBordered bodyStyle={{ maxHeight: 420, overflowY: 'auto', paddingBlock: 4 }}>
      {!todo.length ? <Empty description={t('مفيش حاجة متأخرة 👌')} image={Empty.PRESENTED_IMAGE_SIMPLE} /> : (
        <List dataSource={todo} renderItem={(l: any) => {
          const ph = String(l.phone || '').replace(/\D/g, '');
          return (
            <List.Item actions={ph ? [
              <Button key="w" size="large" type="text" icon={<MessageOutlined style={{ color: '#22C55E' }} />} href={`https://wa.me/${ph}`} target="_blank" aria-label="WhatsApp" />,
              <Button key="c" size="large" type="text" icon={<PhoneOutlined />} href={`tel:+${ph}`} aria-label={t('اتصال')} />,
            ] : []}>
              <List.Item.Meta style={{ cursor: 'pointer' }} title={<a onClick={() => show('leads', l.id)}>{l.name || <span dir="ltr">{l.phone}</span>}</a>}
                description={<Tag color={STATUS[l.status]?.color}>{STATUS[l.status]?.label || l.status}</Tag>} />
            </List.Item>
          );
        }} />
      )}
    </ProCard>
  );
}

function FeedCard() {
  const feed = useApi<any>('/api/feed?limit=10', [], { poll: POLL, live: ['feed'] });
  return (
    <ProCard title={t('آخر النشاط')} headerBordered bodyStyle={{ maxHeight: 420, overflowY: 'auto', paddingBlock: 4 }}>
      <List size="small" dataSource={feed.data?.events || []} locale={{ emptyText: t('لسه مفيش نشاط') }} renderItem={(e: any) => (
        <List.Item><List.Item.Meta avatar={<span style={{ fontSize: 18 }}>{e.icon || '⚡'}</span>} title={e.title || e.message} description={ago(e.created_at)} /></List.Item>
      )} />
    </ProCard>
  );
}

export function DashboardPage() {
  const { me } = useMe();
  dayjs.locale(isEn ? 'en' : 'ar'); // pro-components بيقلب لغة dayjs العامة لصيني
  return isManager(me) ? <ManagerDashboard /> : <AgentDashboard />;
}

function ManagerDashboard() {
  const { token } = theme.useToken();
  const { me } = useMe();
  const stats = useApi<any>('/api/admin/dashboard/stats', [], { poll: POLL, live: ['leads'] });
  const rep = useApi<any>('/api/reports/section/leads?days=60', [], { poll: POLL * 4 });
  const acc = useApi<any>(me?.perms?.accounts !== false ? '/api/accounts/overview' : null);
  const today = useApi<any>('/api/me/today', [], { poll: POLL, live: ['leads'] });
  const online = useApi<any>('/api/admin/online-users', [], { poll: POLL });
  const [tab, setTab] = useState<'leads' | 'money'>('leads');
  const lg = Grid.useBreakpoint().lg;

  const s = useMemo(() => {
    const r = rep.data;
    if (!r) return null;
    const H = r.headers || [];
    const di = H.indexOf(t("التاريخ")), si = H.indexOf(t("الحالة")), src = H.indexOf(t("المصدر")), ai = H.indexOf(t("الموظف"));
    const cut = dayjs().subtract(30, 'day');
    const days: Record<string, { l: number; w: number }> = {};
    for (let i = 29; i >= 0; i--) days[dayjs().subtract(i, 'day').format('YYYY-MM-DD')] = { l: 0, w: 0 };
    let cur = 0, prev = 0, wonCur = 0, wonPrev = 0, todayN = 0, yestN = 0;
    const bySource: Record<string, number> = {}, byAgent: Record<string, number> = {};
    const t0 = dayjs().format('YYYY-MM-DD'), y0 = dayjs().subtract(1, 'day').format('YYYY-MM-DD');
    for (const row of r.rows || []) {
      const k = String(row[di]).slice(0, 10), d = dayjs(k);
      const won = row[si] === t("صفقة ناجحة") || row[si] === t("فاز");
      if (k === t0) todayN++; if (k === y0) yestN++;
      if (d.isAfter(cut)) {
        cur++; if (won) wonCur++;
        if (days[k]) { days[k].l++; if (won) days[k].w++; }
        const sn = SOURCE[row[src]] || t(row[src] || t("غير محدد")); bySource[sn] = (bySource[sn] || 0) + 1;
        if (ai >= 0 && row[ai] && row[ai] !== t("غير مسند")) byAgent[row[ai]] = (byAgent[row[ai]] || 0) + 1;
      } else { prev++; if (won) wonPrev++; }
    }
    const daily = Object.entries(days).map(([k, v]) => ({ day: dayjs(k).format('D/M'), [t('ليدز')]: v.l, [t('صفقات')]: v.w }));
    return {
      daily, cur, prev, wonCur, wonPrev, todayN, yestN,
      sources: Object.entries(bySource).map(([name, value]) => ({ name, value })).sort((a, b) => b.value - a.value),
      agents: Object.entries(byAgent).map(([name, value]) => ({ name, value })).sort((a, b) => b.value - a.value).slice(0, 7),
    };
  }, [rep.data]);

  const monthly = (acc.data?.monthly || []).slice(-6).map((m: any) => ({ day: m.month, [t('الإيرادات')]: m.revenue || 0, [t('المصروفات')]: m.expenses || 0 }));
  const thisM = acc.data?.monthly?.at(-1), lastM = acc.data?.monthly?.at(-2);
  const funnel: any[] = stats.data?.funnel || [];
  const maxF = Math.max(1, ...funnel.map((f) => f.count));
  const todo = [...(today.data?.urgent || []), ...(today.data?.untouched || []), ...(today.data?.stale || [])];
  const axis = { stroke: token.colorTextTertiary, fontSize: 12 };
  const tip = { background: token.colorBgElevated, border: 'none', borderRadius: 8 };
  const conv = s && s.cur ? Math.round((s.wonCur / s.cur) * 100) : 0;

  return (
    <PageContainer
      header={{ title: t('أهلاً {0} 👋', me?.full_name), subTitle: dayjs().locale(isEn ? 'en' : 'ar').format('dddd D MMMM YYYY') }}
      content={
        <Space size={32} wrap>
          <StatisticCard.Statistic title={t('ليدز النهاردة')} value={s?.todayN ?? '—'} />
          <StatisticCard.Statistic title={t('محتاجين حركة')} value={todo.length} />
          <StatisticCard.Statistic title={t('أونلاين دلوقتي')} value={online.data?.active_count ?? 0} />
        </Space>
      }>
      <div style={{ display: 'grid', gap: 16 }}>
        <StatisticCard.Group direction={Grid.useBreakpoint().lg ? 'row' : 'column'}>
          <StatisticCard loading={!s} statistic={{ title: t('ليدز جديدة · {0} يوم', 30), value: s?.cur ?? 0, description: <Trend cur={s?.cur} prev={s?.prev} /> }}
            chart={s && <Mini data={s.daily} k={t('ليدز')} color="#2563EB" />} />
          <KDiv />
          <StatisticCard loading={!s} statistic={{ title: t('صفقات ناجحة · {0} يوم', 30), value: s?.wonCur ?? 0, description: <Trend cur={s?.wonCur} prev={s?.wonPrev} /> }}
            chart={s && <Mini data={s.daily} k={t('صفقات')} color="#22C55E" />} />
          <KDiv />
          <StatisticCard loading={acc.loading && !acc.data} statistic={{ title: t('إيرادات الشهر'), value: thisM?.revenue != null ? money(thisM.revenue) : '—', description: <Trend cur={thisM?.revenue} prev={lastM?.revenue} /> }} />
          <KDiv />
          <StatisticCard loading={!s} statistic={{ title: t('نسبة التحويل'), value: `${conv}%`, description: <Typography.Text type="secondary">{t('{0} مستنيين توزيع', stats.data?.pool_count ?? 0)}</Typography.Text> }}
            chart={<Progress percent={conv} showInfo={false} strokeColor="#7C3AED" />} />
        </StatisticCard.Group>

        <ProCard gutter={[16, 16]} wrap ghost>
          <ProCard colSpan={{ xs: 24, lg: 14 }} ghost><TodoCard todo={todo} title={t('اعمل دلوقتي')} /></ProCard>
          <ProCard colSpan={{ xs: 24, lg: 10 }} ghost><FeedCard /></ProCard>
        </ProCard>

        <ProCard split={lg ? "vertical" : "horizontal"} headerBordered title={
          <Segmented value={tab} onChange={(v) => setTab(v as any)} options={[{ label: t('الليدز والصفقات'), value: 'leads' }, ...(monthly.length ? [{ label: t('الإيرادات والمصروفات'), value: 'money' }] : [])]} />
        }>
          <ProCard colSpan={{ xs: 24, lg: 16 }}>
            {!s ? <Skeleton active /> : tab === 'leads' ? (
              <ResponsiveContainer width="100%" height={280}>
                <AreaChart data={s.daily}>
                  <defs><linearGradient id="g1" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#2563EB" stopOpacity={0.45} /><stop offset="100%" stopColor="#2563EB" stopOpacity={0} /></linearGradient></defs>
                  <CartesianGrid strokeDasharray="3 3" stroke={token.colorBorderSecondary} />
                  <XAxis dataKey="day" reversed={!isEn} tick={axis} /><YAxis orientation={isEn ? 'left' : 'right'} allowDecimals={false} tick={axis} />
                  <Tooltip contentStyle={tip} />
                  <Area type="monotone" dataKey={t('ليدز')} stroke="#2563EB" fill="url(#g1)" strokeWidth={2} />
                  <Area type="monotone" dataKey={t('صفقات')} stroke="#22C55E" fill="#22C55E22" strokeWidth={2} />
                </AreaChart>
              </ResponsiveContainer>
            ) : (
              <ResponsiveContainer width="100%" height={280}>
                <BarChart data={monthly}>
                  <CartesianGrid strokeDasharray="3 3" stroke={token.colorBorderSecondary} />
                  <XAxis dataKey="day" reversed={!isEn} tick={axis} /><YAxis orientation={isEn ? 'left' : 'right'} tick={axis} />
                  <Tooltip formatter={(v: any) => money(v)} contentStyle={tip} />
                  <Bar dataKey={t('الإيرادات')} fill="#22C55E" radius={[6, 6, 0, 0]} />
                  <Bar dataKey={t('المصروفات')} fill="#EF4444" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </ProCard>
          <ProCard colSpan={{ xs: 24, lg: 8 }} title={t('ترتيب الفريق · ليدز')}>
            {!s ? <Skeleton active /> : !s.agents.length ? <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} /> : (
              <List size="small" split={false} dataSource={s.agents} renderItem={(a: any, i) => (
                <List.Item>
                  <Space><Avatar size={22} style={{ background: i < 3 ? '#2563EB' : token.colorFillSecondary, color: i < 3 ? '#fff' : token.colorText, fontSize: 12 }}>{i + 1}</Avatar>{a.name}</Space>
                  <b>{a.value}</b>
                </List.Item>
              )} />
            )}
          </ProCard>
        </ProCard>

        <ProCard gutter={[16, 16]} wrap ghost>
          <ProCard colSpan={{ xs: 24, lg: 8 }} title={t('الليدز جت منين')} headerBordered>
            {!s ? <Skeleton active /> : !s.sources.length ? <Empty description={t('مفيش ليدز الفترة دي')} /> : (
              <>
                <ResponsiveContainer width="100%" height={190}>
                  <PieChart>
                    <Pie isAnimationActive={false} data={s.sources} dataKey="value" nameKey="name" innerRadius={52} outerRadius={82} paddingAngle={s.sources.length > 1 ? 2 : 0}>
                      {s.sources.map((_, i) => <Cell key={i} fill={COLORS[i % COLORS.length]} />)}
                    </Pie>
                    <Tooltip contentStyle={tip} />
                  </PieChart>
                </ResponsiveContainer>
                {s.sources.slice(0, 6).map((x, i) => (
                  <div key={x.name} style={{ display: 'flex', justifyContent: 'space-between', padding: '4px 0' }}>
                    <span><Badge color={COLORS[i % COLORS.length]} /> {x.name}</span>
                    <span>{x.value} <Typography.Text type="secondary">· {Math.round((x.value / s.cur) * 100)}%</Typography.Text></span>
                  </div>
                ))}
              </>
            )}
          </ProCard>
          <ProCard colSpan={{ xs: 24, lg: 8 }} title={t('مراحل البيع')} headerBordered>
            {!stats.data ? <Skeleton active /> : funnel.map((f, i) => (
              <div key={f.status} style={{ display: 'grid', gridTemplateColumns: '100px 1fr 36px', alignItems: 'center', gap: 8, marginBottom: 10 }}>
                <span>{STATUS[f.status]?.label || f.status}</span>
                <Progress percent={Math.round((f.count / maxF) * 100)} showInfo={false} strokeColor={COLORS[i % COLORS.length]} />
                <b style={{ textAlign: 'end' }}>{f.count}</b>
              </div>
            ))}
          </ProCard>
          <ProCard colSpan={{ xs: 24, lg: 8 }} title={<span>{t('أونلاين دلوقتي')} <Badge color="green" text={online.data?.active_count ?? 0} /></span>} headerBordered bodyStyle={{ maxHeight: 330, overflowY: 'auto' }}>
            <List size="small" dataSource={online.data?.users || []} locale={{ emptyText: t('مفيش حد') }} renderItem={(u: any) => (
              <List.Item>
                <List.Item.Meta avatar={<Badge dot color={u.minutes_ago <= 5 ? 'green' : 'gray'}><Avatar src={u.avatar_url} style={{ background: u.avatar_color }}>{u.full_name?.[0]}</Avatar></Badge>}
                  title={u.full_name} description={t('{0} · {1}', ROLE[u.role] || u.role, u.minutes_ago <= 1 ? t('دلوقتي') : ago(u.last_seen_at))} />
              </List.Item>
            )} />
          </ProCard>
        </ProCard>

      </div>
    </PageContainer>
  );
}

function AgentDashboard() {
  const { me } = useMe();
  const sum = useApi<any>('/api/me/summary', [], { poll: POLL, live: ['leads'] });
  const st = useApi<any>('/api/me/stats?days=30');
  const today = useApi<any>('/api/me/today', [], { poll: POLL, live: ['leads'] });
  const s = st.data?.stats || {};
  const todo = [...(today.data?.urgent || []), ...(today.data?.untouched || []), ...(today.data?.stale || [])];
  const daily = Object.entries(s.daily_breakdown || {}).map(([k, v]: any) => ({ day: dayjs(k).format('D/M'), [t('نشاط')]: typeof v === 'number' ? v : (v?.total ?? 0) }));
  return (
    <PageContainer
      header={{ title: t('أهلاً {0} 👋', me?.full_name), subTitle: t('المستوى {0} · {1} نقطة', sum.data?.me?.level ?? me?.level ?? 1, sum.data?.me?.total_xp ?? 0) }}
      content={<StatisticCard.Statistic title={t('محتاجين حركة النهاردة')} value={todo.length} />}>
      <div style={{ display: 'grid', gap: 16 }}>
        <StatisticCard.Group direction={Grid.useBreakpoint().lg ? 'row' : 'column'}>
          <StatisticCard loading={!sum.data} statistic={{ title: t('ليدزي'), value: sum.data?.total_leads ?? 0 }} />
          <KDiv />
          <StatisticCard loading={!sum.data} statistic={{ title: t('صفقاتي'), value: sum.data?.won ?? 0 }} />
          <KDiv />
          <StatisticCard loading={!st.data} statistic={{ title: t('مكالمات الشهر'), value: s.calls_made ?? 0 }} />
          <KDiv />
          <StatisticCard loading={!st.data} statistic={{ title: t('رسايل الشهر'), value: s.messages_sent ?? 0 }} />
        </StatisticCard.Group>
        <ProCard gutter={[16, 16]} wrap ghost>
          <ProCard colSpan={{ xs: 24, lg: 12 }} ghost><TodoCard todo={todo} title={t('اعمل دلوقتي')} /></ProCard>
          <ProCard colSpan={{ xs: 24, lg: 12 }} title={t('نشاطك آخر {0} يوم', 30)} headerBordered>
            {!daily.length ? <Empty description={t('لسه مفيش نشاط')} /> : (
              <ResponsiveContainer width="100%" height={300}>
                <AreaChart data={daily}><XAxis dataKey="day" reversed={!isEn} /><YAxis orientation={isEn ? 'left' : 'right'} allowDecimals={false} /><Tooltip />
                  <Area type="monotone" dataKey={t('نشاط')} stroke="#2563EB" fill="#2563EB33" /></AreaChart>
              </ResponsiveContainer>
            )}
          </ProCard>
        </ProCard>
      </div>
    </PageContainer>
  );
}
