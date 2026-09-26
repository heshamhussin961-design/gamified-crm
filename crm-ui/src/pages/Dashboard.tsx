import { isEn, t } from '../i18n';
import { useMemo } from 'react';
import { Avatar, Badge, Card, Col, Empty, List, Progress, Row, Skeleton, Statistic, Tag, Typography, theme } from 'antd';
import { ArrowDownOutlined, ArrowUpOutlined } from '@ant-design/icons';
import { useNavigation } from '@refinedev/core';
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import dayjs from 'dayjs';
import { STATUS } from '../api';
import { ago, money, POLL, useApi } from '../hooks';
import { isManager, useMe } from '../me';
import { ROLE } from '../labels';

const COLORS = ['#2563EB', '#7C3AED', '#22C55E', '#F97316', '#06B6D4', '#EAB308', '#EF4444', '#64748B'];

/** رقم + مقارنة بالفترة اللي فاتت. */
function Kpi({ title, value, prev, fmt = (v: number) => v.toLocaleString(), loading }: {
  title: string; value?: number; prev?: number; fmt?: (v: number) => string; loading?: boolean;
}) {
  const diff = value != null && prev != null && prev > 0 ? Math.round(((value - prev) / prev) * 100) : null;
  return (
    <Card className="kpi">
      {loading ? <Skeleton active paragraph={false} /> : (
        <>
          <Statistic title={title} value={value != null ? fmt(value) : '—'} />
          <div style={{ fontSize: 12, marginTop: 4, minHeight: 18 }}>
            {diff != null ? (
              <span style={{ color: diff >= 0 ? '#22C55E' : '#EF4444' }}>
                {diff >= 0 ? <ArrowUpOutlined /> : <ArrowDownOutlined />} {Math.abs(diff)}% <Typography.Text type="secondary">{t('عن الفترة اللي فاتت')}</Typography.Text>
              </span>
            ) : prev === 0 && value ? <Typography.Text type="secondary">{t(t('جديد الفترة دي'))}</Typography.Text> : null}
          </div>
        </>
      )}
    </Card>
  );
}

export function DashboardPage() {
  const { me } = useMe();
  return isManager(me) ? <ManagerDashboard /> : <AgentDashboard />;
}

function ManagerDashboard() {
  const { token } = theme.useToken();
  const { me } = useMe();
  const { show } = useNavigation();
  const stats = useApi<any>('/api/admin/dashboard/stats', [], { poll: POLL });
  const rep = useApi<any>('/api/reports/section/leads?days=60', [], { poll: POLL * 4 });
  const acc = useApi<any>(me?.perms?.accounts !== false ? '/api/accounts/overview' : null);
  const today = useApi<any>('/api/me/today', [], { poll: POLL });
  const online = useApi<any>('/api/admin/online-users', [], { poll: POLL });
  const feed = useApi<any>('/api/feed?limit=8', [], { poll: POLL });

  // ليدز كل يوم (آخر ٣٠ يوم) + مقارنة بالـ٣٠ اللي قبلهم — من تقرير الليدز الكامل
  const series = useMemo(() => {
    const r = rep.data;
    if (!r) return null;
    const di = (r.headers || []).indexOf('التاريخ');
    const si = (r.headers || []).indexOf('الحالة');
    const src = (r.headers || []).indexOf('المصدر');
    const cut = dayjs().subtract(30, 'day');
    const days: Record<string, number> = {};
    for (let i = 29; i >= 0; i--) days[dayjs().subtract(i, 'day').format('YYYY-MM-DD')] = 0;
    let cur = 0, prev = 0, wonCur = 0, wonPrev = 0;
    const bySource: Record<string, number> = {};
    for (const row of r.rows || []) {
      const d = dayjs(String(row[di]).slice(0, 10));
      const won = row[si] === 'صفقة ناجحة' || row[si] === 'فاز';
      if (d.isAfter(cut)) {
        cur++; if (won) wonCur++;
        const k = d.format('YYYY-MM-DD'); if (k in days) days[k]++;
        bySource[t(row[src])] = (bySource[t(row[src])] || 0) + 1;
      } else { prev++; if (won) wonPrev++; }
    }
    return {
      daily: Object.entries(days).map(([k, v]) => ({ day: dayjs(k).format('D/M'), [t('ليدز')]: v })),
      cur, prev, wonCur, wonPrev,
      sources: Object.entries(bySource).map(([name, value]) => ({ name, value })).sort((a, b) => b.value - a.value),
    };
  }, [rep.data]);

  const monthly = (acc.data?.monthly || []).slice(-6).map((m: any) => ({ month: m.month, [t('الإيرادات')]: m.revenue || 0, [t('المصروفات')]: m.expenses || 0 }));
  const thisM = acc.data?.monthly?.at(-1), lastM = acc.data?.monthly?.at(-2);
  const funnel: any[] = stats.data?.funnel || [];
  const maxF = Math.max(1, ...funnel.map((f) => f.count));
  const todo = [...(today.data?.urgent || []), ...(today.data?.untouched || []), ...(today.data?.stale || [])];
  const axis = { stroke: token.colorTextTertiary, fontSize: 12 };

  return (
    <div style={{ display: 'grid', gap: 16 }}>
      <div>
        <Typography.Title level={3} style={{ margin: 0 }}>{t(t('أهلاً {0} 👋'), me?.full_name)}</Typography.Title>
        <Typography.Text type="secondary">{dayjs().format('dddd D MMMM YYYY')}{t(' — آخر ٣٠ يوم مقارنة بالـ٣٠ اللي قبلهم')}</Typography.Text>
      </div>
      <Row gutter={[16, 16]}>
        <Col xs={12} lg={6}><Kpi title={t('ليدز جديدة')} value={series?.cur} prev={series?.prev} loading={!series} /></Col>
        <Col xs={12} lg={6}><Kpi title={t('صفقات ناجحة')} value={series?.wonCur} prev={series?.wonPrev} loading={!series} /></Col>
        <Col xs={12} lg={6}><Kpi title={t('إيرادات الشهر')} value={thisM?.revenue} prev={lastM?.revenue} fmt={(v) => money(v)} loading={acc.loading && !acc.data} /></Col>
        <Col xs={12} lg={6}><Kpi title={t('مستنيين توزيع')} value={stats.data?.pool_count} loading={!stats.data} /></Col>
      </Row>

      <Row gutter={[16, 16]}>
        <Col xs={24} lg={16}>
          <Card title={t('الليدز كل يوم')}>
            {!series ? <Skeleton active /> : (
              <ResponsiveContainer width="100%" height={260}>
                <AreaChart data={series.daily}>
                  <defs><linearGradient id="g1" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#2563EB" stopOpacity={0.5} /><stop offset="100%" stopColor="#2563EB" stopOpacity={0} /></linearGradient></defs>
                  <CartesianGrid strokeDasharray="3 3" stroke={token.colorBorderSecondary} />
                  <XAxis dataKey="day" reversed={!isEn} tick={axis} /><YAxis orientation={isEn ? "left" : "right"} allowDecimals={false} tick={axis} />
                  <Tooltip contentStyle={{ background: token.colorBgElevated, border: 'none', borderRadius: 8 }} />
                  <Area type="monotone" dataKey={t('ليدز')} stroke="#2563EB" fill="url(#g1)" strokeWidth={2} />
                </AreaChart>
              </ResponsiveContainer>
            )}
          </Card>
        </Col>
        <Col xs={24} lg={8}>
          <Card title={t('الليدز جت منين')} style={{ height: '100%' }}>
            {!series ? <Skeleton active /> : !series.sources.length ? <Empty description={t('مفيش ليدز الفترة دي')} /> : (
              <ResponsiveContainer width="100%" height={260}>
                <PieChart>
                  <Pie isAnimationActive={false} data={series.sources} dataKey="value" nameKey="name" innerRadius={55} outerRadius={90} paddingAngle={series.sources.length > 1 ? 2 : 0}>
                    {series.sources.map((_, i) => <Cell key={i} fill={COLORS[i % COLORS.length]} />)}
                  </Pie>
                  <Tooltip contentStyle={{ background: token.colorBgElevated, border: 'none', borderRadius: 8 }} />
                  <Legend iconType="circle" wrapperStyle={{ direction: isEn ? 'ltr' : 'rtl' }} formatter={(v) => <span style={{ marginInline: 6 }}>{v}</span>} />
                </PieChart>
              </ResponsiveContainer>
            )}
          </Card>
        </Col>
      </Row>

      <Row gutter={[16, 16]}>
        <Col xs={24} lg={8}>
          <Card title={<span>{t('المطلوب النهارده')} <Badge count={todo.length} /></span>} styles={{ body: { maxHeight: 320, overflowY: 'auto' } }}>
            {!todo.length ? <Empty description={t('مفيش حاجة متأخرة 👌')} image={Empty.PRESENTED_IMAGE_SIMPLE} /> : (
              <List size="small" dataSource={todo} renderItem={(l: any) => (
                <List.Item style={{ cursor: 'pointer' }} onClick={() => show('leads', l.id)}>
                  <List.Item.Meta title={l.name || l.phone} description={<Tag color={STATUS[l.status]?.color}>{STATUS[l.status]?.label || l.status}</Tag>} />
                </List.Item>
              )} />
            )}
          </Card>
        </Col>
        <Col xs={24} lg={8}>
          <Card title={t('مراحل البيع')}>
            {!stats.data ? <Skeleton active /> : funnel.map((f) => (
              <div key={f.status} style={{ display: 'grid', gridTemplateColumns: '100px 1fr 36px', alignItems: 'center', gap: 8, marginBottom: 8 }}>
                <span>{STATUS[f.status]?.label || f.status}</span>
                <Progress percent={Math.round((f.count / maxF) * 100)} showInfo={false} strokeColor={COLORS[funnel.indexOf(f) % COLORS.length]} />
                <b style={{ textAlign: 'end' }}>{f.count}</b>
              </div>
            ))}
          </Card>
        </Col>
        <Col xs={24} lg={8}>
          <Card title={<span>{t('أونلاين دلوقتي')} <Badge color="green" text={online.data?.active_count ?? 0} /></span>} styles={{ body: { maxHeight: 320, overflowY: 'auto' } }}>
            <List size="small" dataSource={online.data?.users || []} locale={{ emptyText: t('مفيش حد') }} renderItem={(u: any) => (
              <List.Item>
                <List.Item.Meta avatar={<Badge dot color={u.minutes_ago <= 5 ? 'green' : 'gray'}><Avatar src={u.avatar_url} style={{ background: u.avatar_color }}>{u.full_name?.[0]}</Avatar></Badge>}
                  title={u.full_name} description={t('{0} · {1}', ROLE[u.role] || u.role, u.minutes_ago <= 1 ? t('دلوقتي') : ago(u.last_seen_at))} />
              </List.Item>
            )} />
          </Card>
        </Col>
      </Row>

      <Row gutter={[16, 16]}>
        {!!monthly.length && (
          <Col xs={24} lg={14}>
            <Card title={t('الإيرادات والمصروفات')}>
              <ResponsiveContainer width="100%" height={260}>
                <BarChart data={monthly}>
                  <CartesianGrid strokeDasharray="3 3" stroke={token.colorBorderSecondary} />
                  <XAxis dataKey="month" reversed={!isEn} tick={axis} /><YAxis orientation={isEn ? "left" : "right"} tick={axis} />
                  <Tooltip formatter={(v: any) => money(v)} contentStyle={{ background: token.colorBgElevated, border: 'none', borderRadius: 8 }} />
                  <Legend />
                  <Bar dataKey={t('الإيرادات')} fill="#22C55E" radius={[6, 6, 0, 0]} />
                  <Bar dataKey={t('المصروفات')} fill="#EF4444" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </Card>
          </Col>
        )}
        <Col xs={24} lg={monthly.length ? 10 : 24}>
          <Card title={t('آخر النشاط')} styles={{ body: { maxHeight: 300, overflowY: 'auto' } }}>
            <List size="small" dataSource={feed.data?.events || []} locale={{ emptyText: t('لسه مفيش نشاط') }} renderItem={(e: any) => (
              <List.Item><List.Item.Meta avatar={<span style={{ fontSize: 18 }}>{e.icon || '⚡'}</span>} title={e.title || e.message} description={ago(e.created_at)} /></List.Item>
            )} />
          </Card>
        </Col>
      </Row>
    </div>
  );
}

function AgentDashboard() {
  const { me } = useMe();
  const { show } = useNavigation();
  const sum = useApi<any>('/api/me/summary', [], { poll: POLL });
  const st = useApi<any>('/api/me/stats?days=30');
  const today = useApi<any>('/api/me/today', [], { poll: POLL });
  const s = st.data?.stats || {};
  const todo = [...(today.data?.urgent || []), ...(today.data?.untouched || []), ...(today.data?.stale || [])];
  const daily = Object.entries(s.daily_breakdown || {}).map(([k, v]: any) => ({ day: dayjs(k).format('D/M'), [t('نشاط')]: typeof v === 'number' ? v : (v?.total ?? 0) }));
  return (
    <div style={{ display: 'grid', gap: 16 }}>
      <div>
        <Typography.Title level={3} style={{ margin: 0 }}>{t(t('أهلاً {0} 👋'), me?.full_name)}</Typography.Title>
        <Typography.Text type="secondary">{t(t('المستوى {0} · {1} نقطة'), sum.data?.me?.level ?? me?.level ?? 1, sum.data?.me?.total_xp ?? 0)}</Typography.Text>
      </div>
      <Row gutter={[16, 16]}>
        <Col xs={12} lg={6}><Kpi title={t('ليدزي')} value={sum.data?.total_leads} loading={!sum.data} /></Col>
        <Col xs={12} lg={6}><Kpi title={t('صفقاتي')} value={sum.data?.won} loading={!sum.data} /></Col>
        <Col xs={12} lg={6}><Kpi title={t('مكالمات الشهر')} value={s.calls_made} loading={!st.data} /></Col>
        <Col xs={12} lg={6}><Kpi title={t('رسايل الشهر')} value={s.messages_sent} loading={!st.data} /></Col>
      </Row>
      <Row gutter={[16, 16]}>
        <Col xs={24} lg={10}>
          <Card title={<span>{t('المطلوب منك النهارده')} <Badge count={todo.length} /></span>}>
            {!todo.length ? <Empty description={t('مفيش حاجة متأخرة 👌')} /> : (
              <List dataSource={todo} renderItem={(l: any) => (
                <List.Item style={{ cursor: 'pointer' }} onClick={() => show('leads', l.id)}>
                  <List.Item.Meta title={l.name || l.phone} description={<Tag color={STATUS[l.status]?.color}>{STATUS[l.status]?.label}</Tag>} />
                </List.Item>
              )} />
            )}
          </Card>
        </Col>
        <Col xs={24} lg={14}>
          <Card title={t('نشاطك آخر ٣٠ يوم')}>
            {!daily.length ? <Empty description={t('لسه مفيش نشاط')} /> : (
              <ResponsiveContainer width="100%" height={260}>
                <AreaChart data={daily}><XAxis dataKey="day" reversed={!isEn} /><YAxis orientation={isEn ? "left" : "right"} allowDecimals={false} /><Tooltip />
                  <Area type="monotone" dataKey={t('نشاط')} stroke="#2563EB" fill="#2563EB33" /></AreaChart>
              </ResponsiveContainer>
            )}
          </Card>
        </Col>
      </Row>
    </div>
  );
}
