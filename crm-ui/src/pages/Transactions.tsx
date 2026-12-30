import { CommissionReceipt, ReviewBalance, useReceiptReview, type ReceiptIssue } from './CommissionReceipt';
import { useAllListings, useCatalogRead } from './listingData';
import { collectedCommission, dealPath, DEAL_SIZE, readDeals } from './transactionData';
import { t } from '../i18n';
import { useEffect, useState } from 'react';
import { Button, Checkbox, Col, Descriptions, Drawer, Form, Tabs, Input, InputNumber, Modal, Popconfirm, Row, Segmented, Select, Space, Table, Tag } from 'antd';
import { CheckOutlined, DeleteOutlined, PlusOutlined } from '@ant-design/icons';
import { api } from '../api';
import { isManager, useMe } from '../me';
import { d, Err, Kpis, money, PageTitle, useAction, useApi } from '../hooks';
import { opts, PAY_METHOD, PROPERTY_TYPE, TXN_STATUS, TXN_TYPE } from '../labels';

/** The result count covers all matches. Monetary summaries describe this page only. */
export function TransactionsPage() {
  const { me } = useMe();
  const manage = isManager(me);
  const create = manage || me?.role === 'sales_agent' || me?.role === 'telesales';
  const [type, setType] = useState('');
  const [status, setStatus] = useState<string>();
  const [page, setPage] = useState(1);
  const review = useReceiptReview();
  const { data, error, loading, reload } = useCatalogRead(dealPath(page, type, status) + review.suffix, readDeals);
  useEffect(() => {
    if (data && !data.transactions.length && page > 1) setPage(Math.max(1, Math.ceil(data.total / DEAL_SIZE)));
  }, [data, page]);
  const { run } = useAction();
  const [adding, setAdding] = useState(false);
  const [open, setOpen] = useState<any | null>(null);
  const s = data?.summary;
  const reason = open && review.reason(open.id);
  const fresh = reason && !loading && !error
    ? data?.transactions?.find((row: any) => row?.id === open.id) : undefined;
  return (
    <>
      <PageTitle title={t('العمليات والعمولات')} sub={t('إدارة كل العمليات: البيع، الإيجار، العمولات، والموافقات')}
        extra={create && <Button type="primary" icon={<PlusOutlined />} onClick={() => setAdding(true)}>{t('صفقة جديدة')}</Button>} />
      <Err error={error} />
      {error && <Button onClick={() => reload()}>{t('إعادة المحاولة')}</Button>}
      {!error && <Kpis loading={loading} items={[
        [t('إجمالي النتائج'), data?.total ?? '—'], [t('مبالغ الصفحة'), money(s?.total_amount)],
        [t('عمولات الصفحة'), money(s?.total_commission)], [t('بانتظار الموافقة في الصفحة'), s?.pending_count ?? '—'],
      ]} />}
      <Space wrap style={{ marginBottom: 12 }}>
        <Segmented value={type} onChange={(v) => { setType(v as string); setPage(1); }}
          options={[{ value: '', label: t('الكل') }, { value: 'sale', label: t('بيع') }, { value: 'rent', label: t('إيجار') }]} />
        <Select allowClear aria-label={t('كل الحالات')} placeholder={t('كل الحالات')} style={{ width: 170 }} value={status} onChange={v => { setStatus(v); setPage(1); }} options={opts(TXN_STATUS)} />
      </Space>
      {!error && <Table rowKey="id" loading={loading} dataSource={data?.transactions || []} scroll={{ x: 900 }}
        pagination={{current:page, pageSize:DEAL_SIZE, total:data?.total ?? 0, showSizeChanger:false, onChange:setPage}}
        onRow={(r: any) => ({ onClick: (e) => { if (!(e.target as HTMLElement).closest('button')) setOpen(r); }, style: { cursor: 'pointer' } })}
        columns={[
          { title: t('تاريخ العقد'), dataIndex: 'contract_date', render: d },
          { title: t('العقار'), render: (_, r: any) => <Button type="link" onClick={() => setOpen(r)}>{r.listings?.title || r.property_title || t('عملية')}</Button> },
          { title: t('المالك'), render: (_, r: any) => r.owners?.name || (r.party_role === 'owner' ? r.party_name : '') || '—' },
          { title: t('المشتري/المستأجر'), render: (_, r: any) => r.leads?.name || r.party2_name || '—' },
          { title: t('النوع'), dataIndex: 'type', render: (v) => TXN_TYPE[v] || v },
          { title: t('المبلغ'), dataIndex: 'amount', render: money },
          { title: t('العمولة'), dataIndex: 'commission_amount', render: money },
          { title: t('المحصّل من العمولة'), render: (_, r: any) => r.status === 'cancelled' ? '—' : money(collectedCommission(r)[0]) },
          { title: t('الحالة'), dataIndex: 'status', render: (v) => <Tag color={TXN_STATUS[v]?.color}>{TXN_STATUS[v]?.label || v}</Tag> },
          ...(manage ? [{
            title: '', width: 110, render: (_: unknown, r: any) => <Space>
              {r.status === 'pending' && (
                <Popconfirm title={t('نوافق على الصفقة؟')} okText={t('موافقة')} cancelText={t('لأ')}
                  onConfirm={() => run(() => api(`/api/transactions/${r.id}/approve`, { method: 'POST' }), t('اتوافق عليها ✅'), reload)}>
                  <Button size="small" type="text" aria-label={t('موافقة')} icon={<CheckOutlined />} title={t('موافقة')} />
                </Popconfirm>
              )}
              {!r.collection_history?.length && !Number(collectedCommission(r)[0]) && !['paid','collected'].includes(r.payment_status) && <Popconfirm title={t('نمسح الصفقة؟')} okText={t('مسح')} cancelText={t('لأ')}
                onConfirm={() => run(() => api(`/api/transactions/${r.id}`, { method: 'DELETE' }), t('اتمسحت'), reload)}>
                <Button size="small" type="text" danger aria-label={t('مسح')} icon={<DeleteOutlined />} />
              </Popconfirm>}
            </Space>,
          }] : []),
        ]} />}
      {create && adding && <TxnForm open onClose={() => setAdding(false)} onDone={reload} />}
      {reason ? <ReviewBalance reason={reason} fresh={fresh} loading={loading} close={() => setOpen(null)}
        refresh={review.refresh} accept={row => { review.clear(row.id); setOpen(row); }} />
        : <TxnDrawer key={open?.id ?? 'closed'} txn={open} onClose={() => setOpen(null)}
          onReview={cause => review.flag(open.id, cause)} onDone={() => { reload(); setOpen(null); }} />}
    </>
  );
}

function TxnForm({ open, onClose, onDone }: { open: boolean; onClose: () => void; onDone: () => void }) {
  const [form] = Form.useForm();
  const [requestKey] = useState(() => crypto.randomUUID());
  const { run, busy } = useAction();
  const leads = useApi<any>(open ? '/api/leads?per_page=200' : null);
  const listings = useAllListings(open);
  const ext = useApi<any>(open ? '/api/external-sales' : null);
  const P = PROPERTY_TYPE;
  const roles = [{ value: 'owner', label: t('مالك') }, { value: 'buyer', label: t('مشتري') }, { value: 'tenant', label: t('مستأجر') }, { value: 'landlord', label: t('مؤجّر') }];
  return (
    <Modal title={t('عملية جديدة')} open={open} onCancel={onClose} okText={t('حفظ')} cancelText={t('إلغاء')} confirmLoading={busy} destroyOnHidden width={820}
      onOk={() => form.submit()}>
      <Err error={listings.error} />
      {listings.error && <Button onClick={() => listings.reload()}>{t('إعادة المحاولة')}</Button>}
      <Form form={form} layout="vertical" initialValues={{ type: 'sale', commission_rate: 2 }} onFinish={(v) => run(() => api('/api/transactions', { method: 'POST', body: { ...v, request_key: requestKey } }), t('العملية اتضافت ✅'), () => { form.resetFields(); onDone(); onClose(); })}>
        <Tabs items={[
          { key: 'b', label: t('الأساسيات'), forceRender: true, children: <Row gutter={12}>
            <Col xs={24} sm={12} md={8}><Form.Item name="type" label={t('نوع العملية')}><Select options={opts(TXN_TYPE)} /></Form.Item></Col>
            <Col xs={24} sm={12} md={8}><Form.Item name="amount" label={t('المبلغ (د.إ)')} rules={[{ required: true }]}><InputNumber min={0.01} precision={2} style={{ width: '100%' }} /></Form.Item></Col>
            <Col xs={24} sm={12} md={8}><Form.Item name="commission_rate" label={t('نسبة العمولة %')}><InputNumber min={0} max={100} precision={2} style={{ width: '100%' }} /></Form.Item></Col>
            <Col xs={24} sm={12}><Form.Item name="contract_date" label={t('تاريخ العقد')}><Input type="date" /></Form.Item></Col>
            <Col xs={24} sm={12}><Form.Item name="due_date" label={t('تاريخ الاستحقاق')}><Input type="date" /></Form.Item></Col>
            <Col xs={24} sm={12}><Form.Item name="listing_id" label={t('العقار (من المخزون)')}><Select loading={listings.loading} allowClear showSearch optionFilterProp="label" options={(listings.data?.listings || []).map((l: any) => ({ value: l.id, label: `${l.title} · ${l.reference_number || ''}` }))} /></Form.Item></Col>
            <Col xs={24} sm={12}><Form.Item name="lead_id" label={t('العميل (من الليدز)')}><Select allowClear showSearch optionFilterProp="label" options={(leads.data?.leads || []).map((l: any) => ({ value: l.id, label: `${l.name || '—'} · ${l.phone || ''}` }))} /></Form.Item></Col>
            <Col xs={24} sm={12}><Form.Item name="external_sales_id" label={t('سيلز خارجي')}><Select allowClear options={(ext.data?.external_sales || []).map((x: any) => ({ value: x.id, label: x.name }))} /></Form.Item></Col>
            <Col xs={24} sm={12}><Form.Item name="payment_method" label={t('طريقة الدفع')}><Select allowClear options={opts(PAY_METHOD)} /></Form.Item></Col>
            <Col span={24}><Form.Item name="notes" label={t('ملاحظات')}><Input.TextArea autoSize={{ minRows: 2 }} /></Form.Item></Col>
          </Row> },
          { key: 'p', label: t('العقار'), forceRender: true, children: <Row gutter={12}>
            <Col xs={24} sm={12}><Form.Item name="property_type" label={t('نوع العقار')}><Select allowClear options={opts(P)} /></Form.Item></Col>
            <Col xs={24} sm={12}><Form.Item name="property_title" label={t('عنوان العقار')}><Input /></Form.Item></Col>
            <Col xs={24} sm={12} md={16}><Form.Item name="property_address" label={t('العنوان')}><Input /></Form.Item></Col>
            <Col xs={24} sm={12} md={8}><Form.Item name="property_emirate" label={t('الإمارة')}><Select allowClear options={['Dubai', 'Abu Dhabi', 'Sharjah', 'Ajman', 'RAK', 'UAQ', 'Fujairah'].map((e) => ({ value: e, label: e }))} /></Form.Item></Col>
            <Col xs={12} md={6}><Form.Item name="property_size" label={t('المساحة (قدم²)')}><InputNumber min={0} style={{ width: '100%' }} /></Form.Item></Col>
            <Col xs={12} md={6}><Form.Item name="property_bedrooms" label={t('غرف نوم')}><InputNumber min={0} style={{ width: '100%' }} /></Form.Item></Col>
            <Col xs={12} md={6}><Form.Item name="property_bathrooms" label={t('حمامات')}><InputNumber min={0} style={{ width: '100%' }} /></Form.Item></Col>
            <Col xs={12} md={6}><Form.Item name="property_furnished" label={t('مفروشة')} valuePropName="checked"><Checkbox /></Form.Item></Col>
          </Row> },
          ...(['party', 'party2'] as const).map((pp, i) => ({ key: pp, label: i ? t('الطرف الثاني') : t('الطرف الأول'), forceRender: true, children: <Row gutter={12}>
            <Col xs={24} sm={12} md={8}><Form.Item name={`${pp}_role`} label={t('الدور')}><Select allowClear options={roles} /></Form.Item></Col>
            <Col xs={24} sm={12} md={16}><Form.Item name={`${pp}_name`} label={t('الاسم')}><Input /></Form.Item></Col>
            <Col xs={24} sm={12} md={8}><Form.Item name={`${pp}_phone`} label={t('الموبايل')}><Input dir="ltr" /></Form.Item></Col>
            <Col xs={24} sm={12} md={8}><Form.Item name={`${pp}_email`} label={t('الإيميل')}><Input dir="ltr" /></Form.Item></Col>
            <Col xs={24} sm={12} md={8}><Form.Item name={`${pp}_nationality`} label={t('الجنسية')}><Input /></Form.Item></Col>
            <Col xs={24} sm={12} md={8}><Form.Item name={`${pp}_id_number`} label={t('رقم الهوية/الجواز')}><Input /></Form.Item></Col>
          </Row> })),
          { key: 'k', label: t('البروكر'), forceRender: true, children: <Row gutter={12}>
            <Col xs={24} sm={12}><Form.Item name="broker_company" label={t('اسم شركة البروكر')}><Input /></Form.Item></Col>
            <Col xs={24} sm={12}><Form.Item name="broker_agent_name" label={t('اسم البروكر')}><Input /></Form.Item></Col>
            <Col xs={24} sm={12} md={8}><Form.Item name="broker_phone" label={t('الموبايل')}><Input dir="ltr" /></Form.Item></Col>
            <Col xs={24} sm={12} md={8}><Form.Item name="broker_email" label={t('الإيميل')}><Input dir="ltr" /></Form.Item></Col>
            <Col xs={24} sm={12} md={8}><Form.Item name="broker_license" label={t('رقم رخصة البروكر (RERA)')}><Input /></Form.Item></Col>
            <Col xs={24} sm={12} md={8}><Form.Item name="broker_commission_split" label={t('تقسيم العمولة %')}><InputNumber min={0} max={100} style={{ width: '100%' }} /></Form.Item></Col>
            <Col xs={24} sm={12} md={8}><Form.Item name="agent_commission_pct" label={t('نسبة الموظف %')}><InputNumber min={0} max={100} style={{ width: '100%' }} /></Form.Item></Col>
            <Col xs={24} sm={12} md={8}><Form.Item name="company_commission_pct" label={t('نسبة الشركة %')}><InputNumber min={0} max={100} style={{ width: '100%' }} /></Form.Item></Col>
          </Row> },
        ]} />
      </Form>
    </Modal>
  );
}

const PAYMENT: Record<string, { label: string; color: string }> = {
  unpaid: { label: t('مادفعش'), color: 'red' }, partial: { label: t('دفع جزء'), color: 'gold' }, paid: { label: t('دفع كله'), color: 'green' },
  due: { label: t('مادفعش'), color: 'red' }, collected: { label: t('دفع كله'), color: 'green' },
  overdue: { label: t('متأخر'), color: 'red' }, cancelled: TXN_STATUS.cancelled,
};

/** تفاصيل الصفقة + تحصيل دفعة + تغيير الحالة. */
function TxnDrawer({ txn, onClose, onDone, onReview }: {
  txn: any | null; onClose: () => void; onDone: () => void;
  onReview: (reason: ReceiptIssue) => void;
}) {
  const { run, busy } = useAction();
  const [saving, setSaving] = useState(false);
  const { me } = useMe();
  if (!txn) return <Drawer open={false} />;
  const manage = isManager(me);
  const canCollect = (manage || me?.role === 'accountant') && ['approved','completed'].includes(txn.status);
  const canChangeStatus = manage && txn.status !== 'cancelled';
  const payment = txn.status === 'cancelled' ? 'cancelled' : txn.payment_status;
  const [collected, commission] = collectedCommission(txn);
  return (
    <Drawer open={!!txn} onClose={saving ? undefined : onClose} closable={!saving} width={520} title={txn.listings?.title || txn.property_title || t('عملية')}>
      <Descriptions column={1} bordered size="small">
        <Descriptions.Item label={t('النوع')}>{TXN_TYPE[txn.type] || txn.type}</Descriptions.Item>
        <Descriptions.Item label={t('العميل')}>{txn.leads?.name || txn.party_name || '—'}</Descriptions.Item>
        <Descriptions.Item label={t('تاريخ العقد')}>{d(txn.contract_date)}</Descriptions.Item>
        <Descriptions.Item label={t('المبلغ')}>{money(txn.amount)}</Descriptions.Item>
        <Descriptions.Item label={t('العمولة')}>{money(commission)}</Descriptions.Item>
        <Descriptions.Item label={t('المحصّل من العمولة')}>{t('{0} من {1}', money(collected ?? 0), money(commission))}</Descriptions.Item>
        <Descriptions.Item label={t('حالة الدفع')}>{payment ? <Tag color={PAYMENT[payment]?.color}>{PAYMENT[payment]?.label || payment}</Tag> : '—'}</Descriptions.Item>
        <Descriptions.Item label={t('تاريخ التحصيل')}>{d(txn.collected_date)}</Descriptions.Item>
        <Descriptions.Item label={t('تاريخ الاستحقاق')}>{d(txn.due_date)}</Descriptions.Item>
        <Descriptions.Item label={t('اتعملت')}>{d(txn.created_at)}</Descriptions.Item>
        {txn.notes && <Descriptions.Item label={t('ملاحظات')}>{txn.notes}</Descriptions.Item>}
        {!canChangeStatus && <Descriptions.Item label={t('الحالة')}>{TXN_STATUS[txn.status]?.label || txn.status}</Descriptions.Item>}
      </Descriptions>
      {canChangeStatus && <div style={{ marginTop: 16 }}>
        <b>{t('الحالة')}</b>
        <Select disabled={saving || busy} aria-label={t('الحالة')} style={{ width: '100%', marginTop: 6 }} value={txn.status} options={opts(TXN_STATUS)}
          onChange={(status) => run(() => api(`/api/transactions/${txn.id}`, { method: 'PATCH', body: { status, finance_revision: txn.finance_revision } }), t('اتحدّثت ✅'), onDone)} />
      </div>}
      {canCollect && <CommissionReceipt txn={txn} busy={saving || busy} onPending={setSaving}
        onReview={onReview} onDone={onDone} />}
    </Drawer>
  );
}
