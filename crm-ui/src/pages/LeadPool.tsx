import { t } from '../i18n';
import { useState } from 'react';
import { Button, Input, Segmented, Select, Space, Table, Tag } from 'antd';
import { useNavigation } from '@refinedev/core';
import { api, SOURCE, STATUS } from '../api';
import { ago, Err, PageTitle, useAction, useApi } from '../hooks';

/** أرشيف الليدز: ليدز متاحة للكل — استلم أو رجّع. */
export function LeadPoolPage() {
  const { show } = useNavigation();
  const [tab, setTab] = useState<'pool' | 'mine'>('pool');
  const [q, setQ] = useState('');
  const [status, setStatus] = useState<string>();
  const [source, setSource] = useState<string>();
  const [page, setPage] = useState(1);
  const [sel, setSel] = useState<React.Key[]>([]);
  const { run, busy } = useAction();

  const qs = new URLSearchParams({ page: String(page), per_page: '50' });
  if (q) qs.set('search', q);
  if (status) qs.set('status', status);
  if (source) qs.set('source', source);
  const path = tab === 'pool' ? '/api/lead-pool?' + qs : '/api/lead-pool/mine';
  const { data, error, loading, reload } = useApi<any>(path);
  const rows = data?.leads || [];

  const act = (kind: 'claim' | 'release') => run(
    () => api(`/api/lead-pool/${kind}`, { method: 'POST', body: { lead_ids: sel } }),
    kind === 'claim' ? t('استلمت {0} ليد ✅', sel.length) : t('رجّعت {0} ليد للأرشيف', sel.length),
    () => { setSel([]); reload(); },
  );

  return (
    <>
      <PageTitle title={t('أرشيف الليدز')} sub={t('ليدز متاحة للكل — اختار اللي يناسبك واستلمه، ولو مش مناسب رجّعه')} />
      <Err error={error} />
      <Space wrap style={{ marginBottom: 12 }}>
        <Segmented value={tab} onChange={(v) => { setTab(v as any); setSel([]); }}
          options={[{ value: 'pool', label: t('المتاحة') }, { value: 'mine', label: t('اللي استلمتها') }]} />
        {tab === 'pool' && <>
          <Input.Search allowClear aria-label={t('دوّر بالاسم أو الرقم')} placeholder={t('دوّر بالاسم أو الرقم')} style={{ width: 240 }} onSearch={(v) => { setQ(v); setPage(1); }} />
          <Select allowClear aria-label={t('كل الحالات')} placeholder={t('كل الحالات')} style={{ width: 150 }} value={status} onChange={(v) => { setStatus(v); setPage(1); }}
            options={Object.entries(STATUS).map(([value, s]) => ({ value, label: s.label }))} />
          <Select allowClear aria-label={t('كل المصادر')} placeholder={t('كل المصادر')} style={{ width: 150 }} value={source} onChange={(v) => { setSource(v); setPage(1); }}
            options={Object.entries(SOURCE).map(([value, label]) => ({ value, label }))} />
        </>}
      </Space>
      <Space style={{ marginBottom: 12, display: 'flex' }}>
        <span>{sel.length ? t('مختار {0} ليد', sel.length) : t('مفيش حاجة محددة')}</span>
        {tab === 'pool'
          ? <Button type="primary" disabled={!sel.length} loading={busy} onClick={() => act('claim')}>{t('استلم المحدد')}</Button>
          : <Button disabled={!sel.length} loading={busy} onClick={() => act('release')}>{t('رجّع المحدد للأرشيف')}</Button>}
      </Space>
      <Table
        rowKey="id" loading={loading} dataSource={rows} scroll={{ x: 700 }}
        rowSelection={{ selectedRowKeys: sel, onChange: setSel, preserveSelectedRowKeys: true }}
        pagination={tab === 'pool' ? { current: page, pageSize: 50, total: data?.total, onChange: setPage, showSizeChanger: false } : false}
        columns={[
          { title: t('الاسم'), dataIndex: 'name', render: (v, r: any) => <a onClick={() => show('leads', r.id)}>{v || '—'}</a> },
          { title: t('الموبايل'), dataIndex: 'phone', render: (v) => <span dir="ltr">{v}</span> },
          { title: t('الحالة'), dataIndex: 'status', render: (v) => <Tag color={STATUS[v]?.color}>{STATUS[v]?.label || v}</Tag> },
          { title: t('المصدر'), dataIndex: 'source', render: (v) => SOURCE[v] || v || '—' },
          { title: t('التقييم'), dataIndex: 'lead_score', render: (v) => v ?? '—' },
          { title: tab === 'pool' ? t('اتضاف') : t('استلمته'), render: (_, r: any) => ago(tab === 'pool' ? (r.released_at || r.created_at) : r.assigned_at) },
        ]}
      />
    </>
  );
}
