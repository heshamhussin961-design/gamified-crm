import { t, systemText } from '../i18n';
import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router';
import {
  Avatar, Button, Card, Col, DatePicker, Form, Grid, Input, InputNumber, List, Modal, Popconfirm, Row, Segmented, Select, Space, Table, Tag, Typography, message,
} from 'antd';
import { CheckOutlined, CloseOutlined, DeleteOutlined, EditOutlined, LockOutlined, PlusOutlined, TrophyFilled, UnlockOutlined, UserOutlined } from '@ant-design/icons';
import { Alert, Descriptions, Drawer, Progress, Switch, Tabs } from 'antd';
import { PersonalRecord } from '../components/Records';
import { isAdmin, isManager, useMe } from '../me';
import dayjs from 'dayjs';
import { api } from '../api';
import { dateText, dt, Err, PageTitle, useAction, useApi } from '../hooks';
import { ROLE, ROLE_OPTIONS } from '../labels';
import { useEmployees } from './shared';

/** الفريق: الموظفين، إضافة، تعديل، قفل، مسح (حراسة الصلاحيات على السيرفر). */
export function TeamPage() {
  const { data, error, loading, reload } = useApi<any>('/api/admin/employees');
  const { run, busy } = useAction();
  const { me } = useMe();
  const [edit, setEdit] = useState<any | null>(null);
  const [profile, setProfile] = useState<any | null>(null);
  const expiring = useApi<any>(isAdmin(me) ? '/api/personal-records/expiring?days=30' : null);
  const canManage = me?.perms?.accounts !== false;
  return (
    <>
      <PageTitle title={t('الفريق')} sub={t('الموظفين وصلاحياتهم')} extra={<Space wrap>
        {isAdmin(me) && <Popconfirm title={t('نبعت للكل ييجوا يكمّلوا بيانات ملفهم؟')} okText={t('ابعت')} cancelText={t('لأ')}
          onConfirm={() => run(() => api('/api/admin/announce-profile', { method: 'POST' }), t('اتبعت ✅'))}><Button loading={busy}>{t('اطلب تكميل الملفات')}</Button></Popconfirm>}
        {isAdmin(me) && <Popconfirm title={t('نجبر كل الأجهزة تحمّل آخر نسخة؟')} okText={t('أيوه')} cancelText={t('لأ')}
          onConfirm={() => run(() => api('/api/admin/force-refresh', { method: 'POST' }), t('اتبعت أمر التحديث ✅'))}><Button loading={busy}>{t('تحديث كل الأجهزة')}</Button></Popconfirm>}
        {canManage && <Button type="primary" icon={<PlusOutlined />} onClick={() => setEdit({})}>{t('موظف جديد')}</Button>}
      </Space>} />
      {!!expiring.data?.count && (
        <Alert type="warning" showIcon style={{ marginBottom: 16 }} message={t('⚠️ {0} مستند قرّب ينتهي', expiring.data.count) + (expiring.data.expired_count ? t(' — منهم {0} منتهي خلاص', expiring.data.expired_count) : '')}
          description={(expiring.data.expiring || []).slice(0, 6).map((x: any, i: number) => <div key={i}>{x.name || x.full_name}: {x.label || x.field} — {x.date || x.expires_on}</div>)} />
      )}
      <Err error={error} />
      <Table rowKey="id" loading={loading} dataSource={data?.employees || []} scroll={{ x: 850 }}
        columns={[
          {
            title: t('الموظف'), render: (_, r: any) => <Space>
              <Avatar style={{ background: r.avatar_color || '#2563EB' }}>{(r.full_name || '?')[0]}</Avatar>
              <div><b>{r.full_name}</b><div style={{ fontSize: 12, opacity: 0.6 }} dir="ltr">{r.email}</div></div>
            </Space>,
          },
          { title: t('الدور'), dataIndex: 'role', render: (v) => <Tag color="blue">{ROLE[v] || v}</Tag> },
          { title: t('الحالة'), render: (_, r: any) => r.is_locked ? <Tag color="red">{t('مقفول')}</Tag> : r.is_active ? <Tag color="green">{t('نشط')}</Tag> : <Tag>{t('موقوف')}</Tag> },
          { title: t('الليدز'), dataIndex: 'total_leads' },
          { title: t('الصفقات'), dataIndex: 'total_deals' },
          {
            title: '', width: 160, render: (_, r: any) => <Space>
              <Button size="small" type="text" icon={<UserOutlined />} title={t('الملف')} aria-label={t('الملف') + ' · ' + r.full_name} onClick={() => setProfile(r)} />
              {canManage && <Button size="small" type="text" aria-label={t('تعديل') + ' · ' + r.full_name} icon={<EditOutlined />} onClick={() => setEdit(r)} />}
              <Popconfirm title={r.is_locked ? t('نفتح الحساب؟') : t('نقفل الحساب؟')} okText={t('أيوه')} cancelText={t('لأ')}
                onConfirm={() => run(() => api(`/api/admin/employees/${r.id}/${r.is_locked ? 'unlock' : 'lock'}`, { method: 'POST' }),
                  r.is_locked ? t('الحساب اتفتح') : t('الحساب اتقفل'), reload)}>
                <Button size="small" type="text" aria-label={(r.is_locked ? t('فتح الحساب') : t('قفل الحساب')) + ' · ' + r.full_name} icon={r.is_locked ? <UnlockOutlined /> : <LockOutlined />} />
              </Popconfirm>
              <Popconfirm title={t('نمسح الموظف؟')} description={t('الليدز بتاعته هترجع من غير مسؤول')} okText={t('مسح')} cancelText={t('لأ')}
                onConfirm={() => run(() => api(`/api/admin/employees/${r.id}`, { method: 'DELETE' }), t('اتمسح'), reload)}>
                <Button size="small" type="text" danger aria-label={t('مسح') + ' · ' + r.full_name} icon={<DeleteOutlined />} />
              </Popconfirm>
            </Space>,
          },
        ]} />
      <EmployeeForm value={edit} onClose={() => setEdit(null)} onDone={reload} />
      <EmployeeProfile emp={profile} onClose={() => setProfile(null)} onDone={reload} />
    </>
  );
}

/** ملف الموظف: بياناته الشخصية ومستنداته، وسجل حضوره، ورجوع ليدزه. */
function EmployeeProfile({ emp, onClose, onDone }: { emp: any | null; onClose: () => void; onDone: () => void }) {
  const hist = useApi<any>(emp ? `/api/admin/attendance/employee/${emp.id}?limit=90` : null);
  const { run, busy } = useAction();
  return (
    <Drawer open={!!emp} onClose={onClose} width={720} title={emp?.full_name}
      extra={emp && <Popconfirm title={t('نرجّع كل ليدز الموظف ده للأرشيف؟')} okText={t('أيوه')} cancelText={t('لأ')}
        onConfirm={() => run(() => api(`/api/admin/employees/${emp.id}/return-leads`, { method: 'POST', body: {} }), t('الليدز رجعت ✅'), onDone)}>
        <Button loading={busy}>{t('رجّع ليدزه')}</Button></Popconfirm>}>
      {emp && <Tabs items={[
        {
          key: 'i', label: t('نظرة'), children: <Descriptions column={1} bordered size="small">
            <Descriptions.Item label={t('الإيميل')}><span dir="ltr">{emp.email}</span></Descriptions.Item>
            <Descriptions.Item label={t('الدور')}>{ROLE[emp.role] || emp.role}</Descriptions.Item>
            <Descriptions.Item label={t(t('المستوى'))}>{t(t('{0} · {1} نقطة'), emp.level, emp.total_xp)}</Descriptions.Item>
            <Descriptions.Item label={t('الليدز / الصفقات')}>{emp.total_leads ?? 0} / {emp.total_deals ?? 0}</Descriptions.Item>
            <Descriptions.Item label={t('انضم')}>{dt(emp.created_at)}</Descriptions.Item>
          </Descriptions>,
        },
        { key: 'p', label: t('الملف الشخصي'), children: <PersonalRecord type="employee" id={emp.id} /> },
        {
          key: 'a', label: t('سجل الحضور'), children: <Table size="small" rowKey="id" loading={hist.loading} dataSource={hist.data?.history || []}
            columns={[{ title: t('اليوم'), dataIndex: 'date' }, { title: t('حضور'), dataIndex: 'check_in', render: (v) => (v ? dateText(v, 'h:mm a') : '—') },
              { title: t('انصراف'), dataIndex: 'check_out', render: (v) => (v ? dateText(v, 'h:mm a') : '—') },
              { title: t('ساعات'), dataIndex: 'total_hours', render: (v) => (v != null ? Number(v).toFixed(1) : '—') }]} />,
        },
      ]} />}
    </Drawer>
  );
}

/** التارجت الشهري لكل موظف والمتحقق منه. */
export function TargetsPage() {
  const { data, error, loading, reload } = useApi<any>('/api/staff/targets');
  const { run } = useAction();
  const metrics: Record<string, string> = Object.fromEntries(Object.entries(data?.metrics || {}).map(([k, v]) => [k, systemText(String(v))]));
  const [edit, setEdit] = useState<any | null>(null);
  // During the opening animation focus can still be on the launcher.
  // Once focus enters a dialog Ant Design owns Escape, including nested controls.
  useEffect(() => {
    if (!edit) return;
    const earlyCancel = (event: KeyboardEvent) => {
      if (event.key !== 'Escape' || event.defaultPrevented || event.isComposing) return;
      if (event.target instanceof Element && event.target.closest('[role="dialog"]')) return;
      setEdit(null);
    };
    document.addEventListener('keydown', earlyCancel);
    return () => document.removeEventListener('keydown', earlyCancel);
  }, [edit]);
  const [form] = Form.useForm();
  const mobile = !Grid.useBreakpoint().md;
  // setFieldsValue بيدمج بس — من غير resetFields أرقام الموظف اللي قبله كانت بتفضل وتتحفظ على اللي بعده
  const openEdit = (r: any) => { setEdit(r); form.resetFields(); form.setFieldsValue(r.targets || {}); };
  const cell = (r: any, k: string) => {
    const tg = Number(r.targets?.[k] || 0), a = Number(r.achieved?.[k] || 0);
    return tg ? <div style={{ minWidth: 110 }}><div>{a} / {tg}</div><Progress percent={Math.min(100, Math.round((a / tg) * 100))} size="small" showInfo={false} /></div>
      : <span>{a} <Typography.Text type="secondary">{t('(مفيش تارجت)')}</Typography.Text></span>;
  };
  const editBtn = (r: any) => <Button size="small" type="text" aria-label={t('تعديل') + ' · ' + r.full_name} icon={<EditOutlined />} onClick={() => openEdit(r)} />;
  return (
    <>
      <PageTitle title={t('التارجت الشهري')} sub={t('المطلوب من كل موظف الشهر ده واللي اتحقق')} />
      <Err error={error} />
      {mobile ? (
        // على الموبايل الجدول كان أعرض من الشاشة — كارت لكل موظف زي قايمة الليدز
        <List loading={loading} dataSource={data?.staff || []} rowKey="id" renderItem={(r: any) => (
          <Card size="small" style={{ marginBottom: 12 }} title={r.full_name} extra={editBtn(r)}>
            {Object.entries(metrics).map(([k, label]) => (
              <div key={k} style={{ marginBottom: 8 }}><Typography.Text type="secondary" style={{ fontSize: 12 }}>{label}</Typography.Text>{cell(r, k)}</div>
            ))}
          </Card>
        )} />
      ) : (
      <Table rowKey="id" loading={loading} dataSource={data?.staff || []} scroll={{ x: 800 }}
        columns={[
          { title: t('الموظف'), dataIndex: 'full_name' },
          ...Object.entries(metrics).map(([k, label]) => ({
            title: label, key: k, render: (_: any, r: any) => cell(r, k),
          })),
          { title: '', width: 60, render: (_: any, r: any) => editBtn(r) },
        ]} />
      )}
      <Modal title={t('تارجت {0}', edit?.full_name || '')} open={!!edit} onCancel={() => setEdit(null)} okText={t('حفظ')} cancelText={t('إلغاء')}
        onOk={() => form.submit()}>
        <Form form={form} layout="vertical" onFinish={(v) => run(() => api(`/api/staff/${edit.id}/targets`, { method: 'PUT', body: v }), t('اتحفظ ✅'), () => { setEdit(null); reload(); })}>
          {Object.entries(metrics).map(([k, label]) => <Form.Item key={k} name={k} label={label}><InputNumber min={0} style={{ width: '100%' }} /></Form.Item>)}
        </Form>
      </Modal>
    </>
  );
}

/** تقرير الموظفين: ليدز كل واحد بالحالات + المكالمات والرسايل. */
export function EmpReportPage() {
  const { me } = useMe();
  if (!me?.id || !isManager(me)) return null;
  return <EmployeeReport key={me.id} />;
}

function EmployeeReport() {
  const [params] = useSearchParams();
  const employee = params.get('employee');
  const { data, error, loading } = useApi<any>('/api/admin/employees/report');
  const rows = data?.report || [];
  return (
    <>
      <PageTitle title={t('تقرير الموظفين')} sub={employee === null && data ? t('ليدز من غير مسؤول: {0}', data.unassigned) : undefined} />
      <Err error={error} />
      <Table rowKey="id" loading={loading} dataSource={employee === null ? rows : rows.filter((row: { id: string }) => row.id === employee)} scroll={{ x: 800 }}
        columns={[
          { title: t('الموظف'), dataIndex: 'name' }, { title: t('الدور'), dataIndex: 'role', render: (v) => ROLE[v] || v },
          { title: t('الليدز'), dataIndex: 'total_leads' }, { title: t('مكالمات'), dataIndex: 'calls' }, { title: t('رسايل'), dataIndex: 'messages' }, { title: t('صفقات'), dataIndex: 'deals' },
          { title: t('بالحالات'), dataIndex: 'by_status', render: (v: any) => Object.entries(v || {}).map(([k, n]) => <Tag key={k}>{k}: {String(n)}</Tag>) },
        ]} />
    </>
  );
}

function EmployeeForm({ value, onClose, onDone }: { value: any | null; onClose: () => void; onDone: () => void }) {
  const [form] = Form.useForm();
  const { run, busy } = useAction();
  const isEdit = !!value?.id;
  return (
    <Modal title={isEdit ? t('تعديل موظف') : t('موظف جديد')} open={!!value} onCancel={onClose} okText={t('حفظ')} cancelText={t('إلغاء')}
      confirmLoading={busy} destroyOnHidden afterOpenChange={(o) => o && form.setFieldsValue({ role: 'sales_agent', ...value })}
      onOk={() => form.submit()}>
      <Form form={form} layout="vertical" onFinish={(v) => {
        const body = { ...v };
        if (isEdit && !body.password) delete body.password;
        return run(() => api(isEdit ? `/api/admin/employees/${value.id}` : '/api/admin/employees', { method: isEdit ? 'PATCH' : 'POST', body }),
          isEdit ? t('اتعدّل ✅') : t('الموظف اتضاف ✅'), () => { onDone(); onClose(); });
      }}>
        <Form.Item name="full_name" label={t('الاسم')} rules={[{ required: true, message: t('الاسم مطلوب') }]}><Input /></Form.Item>
        <Form.Item name="email" label={t('الإيميل')} rules={[{ required: !isEdit, type: 'email', message: t('إيميل صحيح') }]}><Input dir="ltr" disabled={isEdit} /></Form.Item>
        <Form.Item name="password" label={isEdit ? t('باسورد جديد (سيبه فاضي لو مش هتغيّره)') : t('الباسورد')}
          rules={[{ required: !isEdit, min: 8, message: t('٨ حروف على الأقل') }]}><Input.Password dir="ltr" /></Form.Item>
        <Form.Item name="role" label={t('الدور')}><Select options={ROLE_OPTIONS} /></Form.Item>
        <Form.Item name="phone" label={t('الموبايل')}><Input dir="ltr" /></Form.Item>
        <Form.Item name="title" label={t('المسمى')}><Input /></Form.Item>
      </Form>
    </Modal>
  );
}

/** الحضور والانصراف: النهارده + ملخص الشهر. */
export function AttendancePage() {
  const { me: user } = useMe();
  const mgr = isManager(user);
  const [tab, setTab] = useState<'day' | 'month'>(() =>
    mgr && new URLSearchParams(location.search).get('tab') === 'month' ? 'month' : 'day');
  const [day, setDay] = useState(dayjs());
  const [month, setMonth] = useState(dayjs());
  const me = useApi<any>('/api/attendance/status');
  // جدول اليوم والشهر للمدير بس (السيرفر بيرجّع 403 لغيره) — الباقي يشوف سجله هو
  const own = useApi<any>(user && !mgr ? '/api/attendance/history?limit=90' : null);
  const daily = useApi<any>(mgr && tab === 'day' ? `/api/admin/attendance?date=${day.format('YYYY-MM-DD')}` : null);
  const monthly = useApi<any>(mgr && tab === 'month' ? `/api/admin/attendance/monthly?year=${month.year()}&month=${month.month() + 1}` : null);
  const { run, busy } = useAction();
  const st = me.data?.status;
  const punch = (kind: 'checkin' | 'checkout') => run(async () => {
    const pos = await new Promise<GeolocationPosition | null>((res) =>
      navigator.geolocation ? navigator.geolocation.getCurrentPosition(res, () => res(null), { timeout: 8000 }) : res(null));
    await api(`/api/attendance/${kind}`, {
      method: 'POST',
      body: pos ? { latitude: pos.coords.latitude, longitude: pos.coords.longitude, accuracy: pos.coords.accuracy } : {},
    });
  }, kind === 'checkin' ? t('سجّلت حضور ✅') : t('سجّلت انصراف ✅'), () => { me.reload(); if (mgr) daily.reload(); else own.reload(); });
  return (
    <>
      <PageTitle title={t('الحضور والانصراف')} extra={<Space>
        {st === 'not_checked_in' && <Button type="primary" loading={busy} onClick={() => punch('checkin')}>{t(t('تسجيل حضور'))}</Button>}
        {st === 'checked_in' && <Button loading={busy} onClick={() => punch('checkout')}>{t(t('تسجيل انصراف'))}</Button>}
        {st === 'checked_out' && <Tag color="green">{t(t('خلصت يومك ✅'))}</Tag>}
      </Space>} />
      {!mgr ? (
        <>
          <Err error={own.error} />
          <Table size="small" rowKey="id" loading={own.loading} dataSource={own.data?.history || []}
            columns={[{ title: t('اليوم'), dataIndex: 'date' }, { title: t('حضور'), dataIndex: 'check_in', render: (v) => (v ? dateText(v, 'h:mm a') : '—') },
              { title: t('انصراف'), dataIndex: 'check_out', render: (v) => (v ? dateText(v, 'h:mm a') : '—') },
              { title: t('ساعات'), dataIndex: 'total_hours', render: (v) => (v != null ? Number(v).toFixed(1) : '—') }]} />
        </>
      ) : <>
      <Space style={{ marginBottom: 12 }} wrap>
        <Segmented value={tab} onChange={(v) => setTab(v as any)} options={[{ value: 'day', label: t('يوم') }, { value: 'month', label: t('الشهر') }]} />
        {tab === 'day' ? <DatePicker aria-label={t('يوم الحضور')} value={day} onChange={(v) => v && setDay(v)} allowClear={false} />
          : <DatePicker aria-label={t('شهر الحضور')} picker="month"  value={month} onChange={(v) => v && setMonth(v)} allowClear={false} />}
      </Space>
      <OfficeGps />
      <Err error={tab === 'day' ? daily.error : monthly.error} />
      {tab === 'day' ? (
        <Table rowKey="id" loading={daily.loading} dataSource={daily.data?.records || []}
          columns={[
            { title: t('الموظف'), render: (_, r: any) => r.employees?.full_name || '—' },
            { title: t('الحضور'), dataIndex: 'check_in', render: (v) => (v ? dateText(v, 'h:mm a') : '—') },
            { title: t('الانصراف'), dataIndex: 'check_out', render: (v) => (v ? dateText(v, 'h:mm a') : '—') },
            { title: t('الساعات'), dataIndex: 'total_hours', render: (v) => (v != null ? Number(v).toFixed(1) : '—') },
            { title: 'GPS', dataIndex: 'gps_verified', render: (v) => (v ? <CheckOutlined /> : <CloseOutlined style={{ opacity: 0.4 }} />) },
          ]} />
      ) : (
        <Table rowKey="employee_id" loading={monthly.loading} dataSource={monthly.data?.summary || []}
          columns={[
            { title: t('الموظف'), dataIndex: 'full_name' },
            { title: t('أيام حضور'), dataIndex: 'days_present' },
            { title: t('تأخير'), dataIndex: 'days_late' },
            { title: t('غياب'), dataIndex: 'days_absent' },
            { title: t('متوسط الحضور'), dataIndex: 'avg_checkin' },
            { title: t('إجمالي الساعات'), dataIndex: 'total_hours', render: (v) => (v != null ? Number(v).toFixed(1) : '—') },
          ]} />
      )}
      </>}
    </>
  );
}

const WF_STATUS: Record<string, { label: string; color: string }> = {
  pending: { label: t('مستنية'), color: 'gold' }, approved: { label: t('اتوافق عليها'), color: 'green' }, rejected: { label: t('اترفضت'), color: 'red' },
};

/** الموافقات: طلبات مستنية قرار. */
export function WorkflowPage() {
  const [status, setStatus] = useState('pending');
  const { data, error, loading, reload } = useApi<any>(`/api/workflows?status=${status}`);
  const { run } = useAction();
  return (
    <>
      <PageTitle title={t('الموافقات')} />
      <Err error={error} />
      <Segmented style={{ marginBottom: 12 }} value={status} onChange={(v) => setStatus(v as string)}
        options={Object.entries(WF_STATUS).map(([value, s]) => ({ value, label: s.label }))} />
      <Table rowKey="id" loading={loading} dataSource={data?.workflows || []} scroll={{ x: 700 }}
        columns={[
          { title: t('الطلب'), render: (_, r: any) => r.title || r.type },
          { title: t('من'), render: (_, r: any) => r.requester?.full_name || '—' },
          { title: t('التاريخ'), dataIndex: 'created_at', render: dt },
          { title: t('الحالة'), dataIndex: 'status', render: (v) => <Tag color={WF_STATUS[v]?.color}>{WF_STATUS[v]?.label || v}</Tag> },
          {
            title: '', render: (_, r: any) => r.status === 'pending' && <Space>
              <Button size="small" type="primary" onClick={() => run(() => api(`/api/workflows/${r.id}/approve`, { method: 'POST' }), t('اتوافق ✅'), reload)}>{t('موافقة')}</Button>
              <Button size="small" danger onClick={() => run(() => api(`/api/workflows/${r.id}/reject`, { method: 'POST' }), t('اترفض'), reload)}>{t('رفض')}</Button>
            </Space>,
          },
        ]} />
    </>
  );
}

/** لوحة الشرف: النقاط والصفقات. */
export function LeaderboardPage() {
  const [period, setPeriod] = useState('monthly');
  const { data, error, loading } = useApi<any>(`/api/leaderboard?period=${period}`);
  const medal = ['#F59E0B', '#94A3B8', '#B45309'];
  return (
    <>
      <PageTitle title={t('لوحة الشرف')} />
      <Err error={error} />
      <Segmented style={{ marginBottom: 12 }} value={period} onChange={(v) => setPeriod(v as string)}
        options={[{ value: 'daily', label: t('النهارده') }, { value: 'weekly', label: t('الأسبوع') }, { value: 'monthly', label: t('الشهر') }, { value: 'all_time', label: t('كل الوقت') }]} />
      <Table rowKey={(r: any) => `${r.rank}-${r.employee_id}`} loading={loading} dataSource={data?.leaderboard || []} pagination={false}
        columns={[
          // ترتيب الصف المعروض — رقم السيرفر كان بيقفز من 1 لـ6
          { title: '#', key: 'rank', width: 60, render: (_v, _r, i) => (i < 3 ? <TrophyFilled style={{ color: medal[i], fontSize: 18 }} /> : i + 1) },
          { title: t('الموظف'), render: (_, r: any) => r.employees?.full_name || '—' },
          { title: t('المستوى'), render: (_, r: any) => r.employees?.level ?? '—' },
          { title: t('النقاط'), dataIndex: 'total_xp' },
          { title: t('الصفقات'), dataIndex: 'deals_closed' },
        ]} />
    </>
  );
}

/** الشراكات: شريك بتتقسم معاه عمولة الليدز المشتركة. */
export function PartnershipsPage() {
  const { data, error, loading, reload } = useApi<any>('/api/partnerships/my');
  const emps = useEmployees();
  const { run, busy } = useAction();
  const [form] = Form.useForm();
  const p = data?.partnership;
  return (
    <>
      <PageTitle title={t('الشراكات')} sub={t('اتنين موظفين بيشتغلوا مع بعض ويقسموا عمولة الليدز المشتركة')} />
      <Err error={error} />
      <Row gutter={16}>
        <Col xs={24} md={12}>
          <Card title={t('شراكتك')} loading={loading}>
            {p ? <Space direction="vertical">
              <div>{t('الشريك:')} <b>{data.partner?.full_name || '—'}</b></div>
              <div>{t('الحالة:')} <Tag>{p.status}</Tag></div>
              <div>{t(t('ليدز مشتركة: {0}'), data.shared_count)}</div>
              {p.status === 'pending' && data.i_am === 'partner' && <Space>
                <Button type="primary" loading={busy} onClick={() => run(() => api(`/api/partnerships/${p.id}/accept`, { method: 'POST' }), t('اتقبلت'), reload)}>{t('قبول')}</Button>
                <Button danger loading={busy} onClick={() => run(() => api(`/api/partnerships/${p.id}/reject`, { method: 'POST' }), t('اترفضت'), reload)}>{t('رفض')}</Button>
              </Space>}
            </Space> : <Typography.Text type="secondary">{t('مالكش شراكة دلوقتي')}</Typography.Text>}
          </Card>
        </Col>
        {!p && (
          <Col xs={24} md={12}>
            <Card title={t('ادعي شريك')}>
              <Form form={form} layout="vertical" initialValues={{ requester_share: 50, partner_share: 50 }}
                onFinish={(v) => run(() => api('/api/partnerships/invite', { method: 'POST', body: v }), t('الدعوة اتبعتت ✅'), reload)}>
                <Form.Item name="partner_id" label={t('الشريك')} rules={[{ required: true, message: t('اختار حد') }]}>
                  <Select options={emps.map((e) => ({ value: e.id, label: e.full_name }))} />
                </Form.Item>
                <Row gutter={12}>
                  <Col span={12}><Form.Item name="requester_share" label={t('نصيبك %')}><InputNumber min={0} max={100} style={{ width: '100%' }} /></Form.Item></Col>
                  <Col span={12}><Form.Item name="partner_share" label={t('نصيبه %')}><InputNumber min={0} max={100} style={{ width: '100%' }} /></Form.Item></Col>
                </Row>
                <Button type="primary" htmlType="submit" loading={busy}>{t('ابعت الدعوة')}</Button>
              </Form>
            </Card>
          </Col>
        )}
      </Row>
    </>
  );
}


/** موقع المكتب لتسجيل الحضور بالـGPS (للأدمن). */
function OfficeGps() {
  const { me } = useMe();
  const { data, reload } = useApi<any>(isAdmin(me) ? '/api/admin/attendance/office' : null);
  const { run, busy } = useAction();
  const [form] = Form.useForm();
  if (!isAdmin(me) || !data) return null;
  return (
    <Card size="small" title={t('📍 موقع المكتب (للحضور بالـGPS)')} style={{ marginBottom: 16 }} extra={<Tag color={data.configured ? 'green' : 'default'}>{data.configured ? t('متظبط') : t('مش متظبط')}</Tag>}>
      <Form form={form} layout="inline" initialValues={data}
        onFinish={(v) => run(() => api('/api/admin/attendance/office', { method: 'POST', body: v }), t('اتحفظ ✅'), reload)}>
        <Form.Item name="lat" label={t('خط العرض')}><InputNumber style={{ width: 130 }} step={0.0001} /></Form.Item>
        <Form.Item name="lng" label={t('خط الطول')}><InputNumber style={{ width: 130 }} step={0.0001} /></Form.Item>
        <Form.Item name="radius_m" label={t('النطاق (متر)')}><InputNumber min={20} style={{ width: 100 }} /></Form.Item>
        <Form.Item name="require_gps" label={t('إجباري')} valuePropName="checked"><Switch /></Form.Item>
        <Button onClick={() => {
          // من غير رسالة فشل الزرار كان بيبان «مش شغال» لما الإذن مرفوض أو المتصفح مالوش GPS
          if (!navigator.geolocation) { message.error(t('المتصفح ده مابيدعمش تحديد الموقع')); return; }
          const hide = message.loading(t('بنجيب موقعك…'), 0);
          navigator.geolocation.getCurrentPosition(
            (p) => { hide(); form.setFieldsValue({ lat: p.coords.latitude, lng: p.coords.longitude }); message.success(t('اتحدد الموقع ✅')); },
            () => { hide(); message.error(t('مقدرناش نجيب موقعك — اسمح للمتصفح بالموقع وجرّب تاني')); },
            { timeout: 10000 });
        }}>{t('موقعي دلوقتي')}</Button>
        <Button type="primary" htmlType="submit" loading={busy} style={{ marginInlineStart: 8 }}>{t('حفظ')}</Button>
      </Form>
    </Card>
  );
}
