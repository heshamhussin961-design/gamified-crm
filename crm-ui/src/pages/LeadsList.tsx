import { LeadPeek, LeadIdentity, LeadScore, LeadsHeading, LeadControls } from '../WorkspaceTools';
import { isEn as previewEnglish } from '../i18n';
import { t } from '../i18n';
import { useCallback, useEffect, useRef, useState } from 'react';
import { useTable } from '@refinedev/antd';
import { useNavigation } from '@refinedev/core';
import {
  Alert, App, Button, Card, Grid, Input, List as AList, Modal, Popconfirm, Segmented, Select, Space, Table, Tag, Tooltip, Typography, Upload,
} from 'antd';
import {
  AppstoreOutlined, DeleteOutlined, DownloadOutlined, FireFilled, PlusOutlined, SearchOutlined, TableOutlined, UploadOutlined,
} from '@ant-design/icons';
import dayjs from 'dayjs';
import { api, apiUpload, SOURCE, STATUS } from '../api';
import { ago, downloadCsv, Err, POLL, useAction, useApi } from '../hooks';
import { isManager, useMe } from '../me';
import { useLive } from '../live';
import { LeadCreate } from './LeadCreate';
import { empName, useEmployees } from './shared';
import { LeadBatchProgress } from '../components/LeadBatchProgress';

/** أولوية الليد: أحمر = جديد بقاله يوم من غير تواصل، برتقالي = ساخن. */
export function leadPriority(l: any): 'late' | 'hot' | null {
  if (l.status === 'new' && !l.contact_count && l.created_at && dayjs().diff(dayjs(l.created_at), 'hour') >= 24) return 'late';
  if (l.quality === 'hot' || (l.lead_score ?? 0) >= 75) return 'hot';
  return null;
}
export const PRIO_STYLE: Record<string, React.CSSProperties> = {
  late: { borderInlineStart: '3px solid #EF4444' },
  hot: { borderInlineStart: '3px solid #F97316' },
};

export function LeadsList() {
  const { me } = useMe();
  const [view, setView] = useState<'table' | 'kanban'>(() => {
    try { return (localStorage.getItem('barq-leads-view') as any) || 'table'; } catch { return 'table'; }
  });
  const setV = (v: 'table' | 'kanban') => { setView(v); try { localStorage.setItem('barq-leads-view', v); } catch { /* مش مهم */ } };
  const [adding, setAdding] = useState(false);
  const [importing, setImporting] = useState(false);
  const [bump, setBump] = useState(0);
  return (
    <section className="lead-workspace">
      <LeadsHeading>
      <Space wrap>
        <Segmented value={view} onChange={(v) => setV(v as any)} options={[
          { value: 'table', icon: <TableOutlined />, label: t('جدول') }, { value: 'kanban', icon: <AppstoreOutlined />, label: t('مراحل') },
        ]} />
        {isManager(me) && <Button icon={<UploadOutlined />} onClick={() => setImporting(true)}>{t('استيراد Excel')}</Button>}
        <Button type="primary" icon={<PlusOutlined />} onClick={() => setAdding(true)}>{t('ليد جديد')}</Button>
      </Space>
      </LeadsHeading>
      {!document.getElementById('office-scope') && <LeadBatchProgress />}
      {view === 'table' ? <LeadsTable key={'t' + bump} /> : <LeadsKanban key={'k' + bump} />}
      <LeadCreate open={adding} onClose={() => setAdding(false)} onDone={() => setBump((b) => b + 1)} />
      <ImportModal open={importing} onClose={() => { setImporting(false); setBump((b) => b + 1); }} />
    </section>
  );
}

function LeadsTable() {
  const { me } = useMe();
  const { show } = useNavigation();
  const emps = useEmployees();
  const { run, busy } = useAction();
  const [sel, setSel] = useState<React.Key[]>([]);
  const [selectedRows, setSelectedRows] = useState<any[]>([]);
  const mobile = !Grid.useBreakpoint().md;
  const colleagues = useApi<any>(isManager(me) ? null : '/api/partnerships/colleagues');
  const batchPolicy = useApi<any>(document.getElementById('office-scope') ? null : '/api/lead-batches');
  const { tableProps, setFilters, filters, tableQuery, currentPage, pageCount, setCurrentPage, setPageSize } = useTable({
    resource: 'leads', pagination: { pageSize: 25 }, filters: { mode: 'server' }, syncWithLocation: true,
    queryOptions: { refetchInterval: POLL * 4 },
  });
  const val = (f: string) => (filters as any[])?.find((x) => x.field === f)?.value;
  const setF = useCallback((field: string, value: unknown) => {
    setSel([]); setSelectedRows([]);
    setCurrentPage(1);
    setFilters([{ field, operator: 'eq', value }], 'merge');
  }, [setCurrentPage, setFilters]);
  // A bookmarked page can disappear after a deletion or reassignment.
  useEffect(() => {
    if (tableQuery.isSuccess && !tableQuery.isPlaceholderData && currentPage > Math.max(1, pageCount)) {
      setCurrentPage(1);
    }
  }, [currentPage, pageCount, setCurrentPage, tableQuery.isSuccess, tableQuery.isPlaceholderData]);
  const batchDefault = useRef(false);
  useEffect(() => {
    if (!batchDefault.current && batchPolicy.data) {
      batchDefault.current = true;
      if (batchPolicy.data.enabled && !(filters as any[])?.some(f => f.field === 'group')) {
        if (batchPolicy.data.fresh_routing || !isManager(me))
          setF('group', batchPolicy.data.fresh_routing ? 'new_inbound' : 'batch');
      }
    }
  }, [batchPolicy.data, filters, me, setF]);
  const advanced = ['status','source','quality','assigned_to'].filter(field=>val(field)).length;
  const rows: any[] = (tableProps.dataSource as any[]) || [];
  const done = () => { setSel([]); setSelectedRows([]); tableQuery.refetch(); };
  // ليد اتغيّر عند أي حد → الجدول يتحدّث خلال ثواني (الـrefetchInterval فوق احتياطي)
  const refetchLive = useCallback(() => { if (!document.hidden) tableQuery.refetch(); }, [tableQuery]);
  useLive(['leads'], refetchLive);
  const bulk = (label: string, fn: (id: string) => Promise<unknown>) => run(async () => {
    const failed: React.Key[] = [];
    let reason = '';
    for (const id of sel) {
      try { await fn(String(id)); }
      catch (e: any) { failed.push(id); reason ||= e.message || t('حصلت مشكلة'); }
    }
    setSel(failed);
    tableQuery.refetch();
    if (failed.length) throw new Error(t('اتنفّذ على {0} ليد، وفشل {1}: {2}', sel.length - failed.length, failed.length, reason));
    setSelectedRows([]);
  }, label);

  const exportRows = (list: any[]) => downloadCsv(t('ليدز-{0}', dayjs().format('YYYY-MM-DD')),
    [t('الاسم'), t('الموبايل'), t('الإيميل'), t('الحالة'), t('المصدر'), t('الموظف'), t('التقييم'), t('اتضاف')],
    list.map((l) => {
      const created = dayjs(l.created_at ?? null);
      return [
        l.name, l.phone, l.email, STATUS[l.status]?.label || l.status, SOURCE[l.source] || l.source,
        empName(emps, l.assigned_to), l.lead_score ?? '', created.isValid() ? created.format('YYYY-MM-DD') : '',
      ];
    }));

  return (
    <>
      <div className="lead-bar"><Segmented className="lead-groups" value={val('group') || ''} onChange={(v) => setF('group', v || undefined)} options={[
        ...(batchPolicy.data?.fresh_routing ? [{ value: 'new_inbound', label: t('الليدز الجديدة / الإعلانات') }, { value: 'backlog', label: t('الليدز القديمة') }] : []),
        ...(batchPolicy.data?.enabled ? [{ value: 'batch', label: t('الدفعة الحالية') }, { value: 'batch_followups', label: t('متابعات الدفعات السابقة') }] : []),
        { value: '', label: t('المتوزّعة') }, { value: 'active', label: t('شغّالة') }, { value: 'deal', label: t('صفقات') },
        ...(isManager(me) ? [{ value: 'pool', label: t('غير موزّعة') }] : []),
      ]} /></div>
      <LeadControls english={previewEnglish} count={advanced} total={tableQuery.data?.total} loading={tableQuery.isFetching}
        search={<Input.Search key={val('q') || ''} allowClear aria-label={t('دوّر بالاسم أو الرقم')}
          prefix={<SearchOutlined/>} placeholder={t('دوّر بالاسم أو الرقم')} defaultValue={val('q')}
          enterButton={t('بحث')} onSearch={v=>setF('q',v.trim() || undefined)}/>}
        tools={<Tooltip title={t('تصدير الصفحة دي')}><Button aria-label={t('تصدير الصفحة دي')}
          icon={<DownloadOutlined/>} onClick={()=>exportRows(rows)}/></Tooltip>}>
        <Space wrap className="lead-filter-controls">
        <Select allowClear aria-label={t('كل الحالات')} placeholder={t('كل الحالات')} style={{ width: 150 }} value={val('status')} onChange={(v) => setF('status', v)}
          options={Object.entries(STATUS).map(([k, s]) => ({ value: k, label: s.label }))} />
        <Select allowClear aria-label={t('كل المصادر')} placeholder={t('كل المصادر')} style={{ width: 150 }} value={val('source')} onChange={(v) => setF('source', v)}
          options={Object.entries(SOURCE).map(([k, l]) => ({ value: k, label: l }))} />
        <Select allowClear aria-label={t('الجودة')} placeholder={t('الجودة')} style={{ width: 120 }} value={val('quality')} onChange={(v) => setF('quality', v)}
          options={[{ value: 'hot', label: t('🔥 ساخن') }, { value: 'warm', label: t('دافي') }, { value: 'cold', label: t('بارد') }]} />
        {isManager(me) && <Select allowClear showSearch optionFilterProp="label" aria-label={t('الموظف')} placeholder={t('الموظف')} style={{ width: 150 }} value={val('assigned_to')}
          onChange={(v) => setF('assigned_to', v)} options={emps.map((e) => ({ value: e.id, label: e.full_name }))} />}
          {advanced>0 && <Button type="link" onClick={()=>{
            setSel([]); setCurrentPage(1);
            setFilters(filters.filter(f=>'field' in f && ['group','q'].includes(f.field)), 'replace');
          }}>{t('مسح كل الفلاتر')}</Button>}
        </Space>
      </LeadControls>
      {tableQuery.isError && <Alert type="error" showIcon message={t('تعذر تحميل النتائج')} action={<Button onClick={()=>tableQuery.refetch()}>{t('إعادة المحاولة')}</Button>}/>}
      {!!sel.length && (
        <Card size="small" style={{ marginBottom: 12, borderColor: '#2563EB' }}>
          <Space wrap>
            <b>{t(t('مختار {0}'), sel.length)}</b>
            {isManager(me) && <Select disabled={busy} aria-label={t('حوّل لـ…')} placeholder={t('حوّل لـ…')} style={{ width: 160 }} showSearch optionFilterProp="label" value={null as any}
              options={emps.map((e) => ({ value: e.id, label: e.full_name }))}
              onChange={(emp) => bulk(t('اتحوّلوا ✅'), (id) => api(`/api/leads/${id}`, { method: 'PATCH', body: { assigned_to: emp } }))} />}
            {!isManager(me) && <Select disabled={busy} aria-label={t('حوّل لزميل…')} placeholder={t('حوّل لزميل…')} style={{ width: 160 }} value={null as any}
              options={(colleagues.data?.colleagues || []).map((c: any) => ({ value: c.id, label: c.full_name }))}
              onChange={(target) => run(() => api('/api/leads/my-transfer', { method: 'POST', body: { lead_ids: sel, target } }), t('اتحوّلوا ✅'), done)} />}
            <Select disabled={busy} aria-label={t('غيّر الحالة لـ…')} placeholder={t('غيّر الحالة لـ…')} style={{ width: 160 }} value={null as any}
              options={Object.entries(STATUS).map(([k, s]) => ({ value: k, label: s.label }))}
              onChange={(st) => bulk(t('الحالة اتغيّرت ✅'), (id) => api(`/api/leads/${id}/status`, { method: 'PATCH', body: { status: st } }))} />
            <Button disabled={busy} icon={<DownloadOutlined />} onClick={() => exportRows(selectedRows.filter((r) => sel.includes(r.id)))}>{t(t('تصدير المحدد'))}</Button>
            {isManager(me) && (
              <Popconfirm title={t('نمسح {0} ليد؟', sel.length)} description={t('المسح نهائي')} okText={t('مسح')} cancelText={t('لأ')}
                onConfirm={() => run(() => api('/api/leads/delete-multiple', { method: 'POST', body: { ids: sel } }), t('اتمسحوا'), done)}>
                <Button danger icon={<DeleteOutlined />} loading={busy}>{t('مسح')}</Button>
              </Popconfirm>
            )}
            <Button disabled={busy} type="text" onClick={() => { setSel([]); setSelectedRows([]); }}>{t('إلغاء')}</Button>
          </Space>
        </Card>
      )}

      <Err error={tableQuery.error?.message} />
      {mobile ? (
        <AList dataSource={rows} loading={tableProps.loading as boolean}
          pagination={tableProps.pagination ? { ...tableProps.pagination, position: 'bottom', size: 'small', simple: true,
            onChange: (page, size) => { setCurrentPage(page); setPageSize(size); } } : false}
          renderItem={(l: any) => (
            <Card size="small" style={{ marginBottom: 8, ...PRIO_STYLE[leadPriority(l) || ''] }} onClick={() => show('leads', l.id)}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 8 }}>
                <b style={{ minWidth: 0, overflowWrap: 'anywhere' }}>{l.name || '—'} {leadPriority(l) === 'hot' && <FireFilled style={{ color: '#F97316' }} />}</b>
                <Tag color={STATUS[l.status]?.color} style={{ flexShrink: 0, marginInlineEnd: 0 }}>{STATUS[l.status]?.label || l.status}</Tag>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 6 }}>
                <span style={{ display: 'inline-flex', gap: 6, alignItems: 'center', fontSize: 12 }}>
                  {t('التقييم')} <LeadScore score={l.lead_score} />
                </span>
                <div dir="ltr" style={{ overflowWrap: 'anywhere', opacity: 0.8, fontSize: 13 }}>{l.phone}</div>
              </div>
              <Typography.Text type="secondary" style={{ display: 'block', fontSize: 12 }}>{SOURCE[l.source] || l.source} · {empName(emps, l.assigned_to)} · {ago(l.created_at)}</Typography.Text>
            </Card>
          )} />
      ) : (
      <Table {...tableProps} rowKey="id" scroll={{ x: 940 }}
        rowSelection={{ selectedRowKeys: sel, onChange: (keys, records) => { setSel(keys); setSelectedRows(records); }, preserveSelectedRowKeys: true, getCheckboxProps: (row: any) => ({ disabled: busy, title: row.name || String(row.id), 'aria-label': t('تحديد الليد {0}', row.name || row.id) }) }}
        onRow={(r: any) => ({ onClick: () => show('leads', r.id), style: { cursor: 'pointer', ...PRIO_STYLE[leadPriority(r) || ''] } })}
        columns={[
          {
            title: t('الاسم'), dataIndex: 'name', render: (v, r: any) => <LeadIdentity name={v || '—'}>
              <LeadPeek name={v || '—'} english={previewEnglish} open={()=>show('leads',r.id)}
                fields={[
                  [t('الحالة'), STATUS[r.status]?.label || r.status],
                  [t('الموظف'), r.assigned_to ? empName(emps, r.assigned_to) : '—'],
                  [t('المصدر'), SOURCE[r.source] || r.source],
                  [t('الهاتف'), r.phone],
                  [t('آخر تواصل'), r.last_contact_at ? ago(r.last_contact_at) : '—'],
                ]}/>
              {leadPriority(r) === 'hot' && <FireFilled style={{ color: '#F97316' }} />}
              {leadPriority(r) === 'late' && <Tag color="red">{t(t('متأخر'))}</Tag>}
            </LeadIdentity>,
          },
          { title: t('الموبايل'), dataIndex: 'phone', className:'lead-number', render: (v) => <span dir="ltr">{v}</span> },
          { title: t('الحالة'), dataIndex: 'status', render: (v) => <Tag color={STATUS[v]?.color}>{STATUS[v]?.label || v}</Tag> },
          { title: t('التقييم'), dataIndex: 'lead_score', render: (v) => <LeadScore score={v}/> },
          { title: t('المصدر'), dataIndex: 'source', render: (v) => SOURCE[v] || v || '—' },
          { title: t('الموظف'), dataIndex: 'assigned_to', render: (v) => (v ? empName(emps, v) : <Typography.Text type="secondary">—</Typography.Text>) },
          { title: t('آخر تواصل'), dataIndex: 'last_contact_at', className:'lead-last', render: ago },
          { title: t('اتضاف'), dataIndex: 'created_at', render: ago },
        ]} />
      )}
    </>
  );
}

const KANBAN = Object.keys(STATUS);

/** مراحل (كانبان): اسحب الليد من عمود لعمود = تغيير حالة. */
function LeadsKanban() {
  const { show } = useNavigation();
  const { message } = App.useApp();
  const [q, setQ] = useState('');
  const policy = useApi<any>(document.getElementById('office-scope') ? null : '/api/lead-batches');
  const [group, setGroup] = useState<string | null>(null);
  const currentGroup = group ?? (policy.data?.fresh_routing ? 'new_inbound' : '');
  const a = useApi<any>(`/api/leads?per_page=200&group=${currentGroup}${q ? '&search=' + encodeURIComponent(q) : ''}`, [], { poll: POLL, live: ['leads'] });
  const [rows, setRows] = useState<any[] | null>(null);
  const list: any[] = rows ?? a.data?.leads ?? [];
  const [drag, setDrag] = useState<string | null>(null);
  // rows = نسخة مؤقتة بس لحد ما الـPATCH يرجع؛ بعدها نرجع لـa.data عشان التحديثات
  // الحيّة (ليدز جديدة، تغييرات الزملاء) تفضل توصل للبورد.
  const move = async (id: string, status: string) => {
    const lead = list.find((l) => l.id === id);
    if (!lead || lead.status === status) return;
    setRows(list.map((l) => (l.id === id ? { ...l, status } : l)));
    try {
      await api(`/api/leads/${id}/status`, { method: 'PATCH', body: { status } });
      a.setData((d: any) => (d?.leads ? { ...d, leads: d.leads.map((l: any) => (l.id === id ? { ...l, status } : l)) } : d));
      message.success(t('{0} ← {1}', lead.name || t('الليد'), STATUS[status].label));
    } catch (e: any) {
      message.error(e.message);
    } finally {
      setRows(null);
    }
  };
  return (
    <>
      {policy.data?.fresh_routing && <Segmented style={{ marginBottom: 12, display: 'block' }} value={currentGroup}
        onChange={(v) => { setRows(null); setGroup(String(v)); }} options={[
          { value: 'new_inbound', label: t('الليدز الجديدة / الإعلانات') },
          { value: 'backlog', label: t('الليدز القديمة') }, { value: '', label: t('المتوزّعة') },
        ]} />}
      <Input.Search allowClear placeholder={t('دوّر بالاسم أو الرقم')} style={{ width: 260, marginBottom: 12 }} onSearch={(v) => { setRows(null); setQ(v); }} />
      <Err error={a.error} />
      <div className="kanban">
        {KANBAN.map((st) => {
          const col = list.filter((l) => l.status === st);
          return (
            <div key={st} className="kanban-col" onDragOver={(e) => e.preventDefault()} onDrop={() => drag && move(drag, st)}>
              <div className="kanban-head"><Tag color={STATUS[st].color}>{STATUS[st].label}</Tag><span>{col.length}</span></div>
              {col.map((l) => (
                <Card key={l.id} size="small" className="kanban-card" draggable onDragStart={() => setDrag(l.id)} onDragEnd={() => setDrag(null)}
                  onClick={() => show('leads', l.id)} style={PRIO_STYLE[leadPriority(l) || '']}>
                  <div style={{ fontWeight: 600 }}>{l.name || '—'} {leadPriority(l) === 'hot' && <FireFilled style={{ color: '#F97316' }} />}</div>
                  <div dir="ltr" style={{ fontSize: 12, opacity: 0.7, textAlign: 'end' }}>{l.phone}</div>
                  <Typography.Text type="secondary" style={{ display: 'block', fontSize: 12, marginTop: 4 }}>{SOURCE[l.source] || l.source} · {ago(l.created_at)}</Typography.Text>
                </Card>
              ))}
              {!col.length && <div className="kanban-empty">{t('اسحب هنا')}</div>}
            </div>
          );
        })}
      </div>
    </>
  );
}

/** استيراد ليدز من Excel/CSV — نفس /api/leads/import بتاع الواجهة القديمة. */
function ImportModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [res, setRes] = useState<any>(null);
  const { run, busy } = useAction();
  const close = () => { onClose(); setRes(null); setFile(null); };
  return (
    <Modal title={t('استيراد ليدز من Excel')} open={open} onCancel={close} okText={t('استيراد')} cancelText={t('قفل')}
      okButtonProps={{ disabled: !file, loading: busy }}
      onOk={() => run(async () => {
        const fd = new FormData();
        fd.append('file', file!);
        setRes(await apiUpload('/api/leads/import', fd));
      }, t('الاستيراد خلص ✅'))}>
      <Typography.Paragraph type="secondary">
        {t('ملف Excel أو CSV فيه عمود للاسم وعمود للموبايل على الأقل. الأرقام المكررة بتتحدّث بدل ما تتضاف مرتين.')}
      </Typography.Paragraph>
      <Upload.Dragger accept=".xlsx,.xls,.csv" maxCount={1} beforeUpload={(f) => { setFile(f); return false; }} onRemove={() => setFile(null)}>
        <p><UploadOutlined style={{ fontSize: 32 }} /></p>
        <p>{t('اسحب الملف هنا أو دوس للاختيار')}</p>
      </Upload.Dragger>
      {res && (
        <Card size="small" style={{ marginTop: 12 }}>
          {Object.entries(res).filter(([, v]) => typeof v !== 'object').map(([k, v]) => <div key={k}><b>{k}</b>: {String(v)}</div>)}
        </Card>
      )}
    </Modal>
  );
}
