import { t } from '../i18n';
import { useState } from 'react';
import { Button, Checkbox, Col, Descriptions, Drawer, Form, Tabs, Input, InputNumber, Modal, Popconfirm, Row, Segmented, Select, Space, Table, Tag } from 'antd';
import { CheckOutlined, DeleteOutlined, PlusOutlined } from '@ant-design/icons';
import { api } from '../api';
import { isManager, useMe } from '../me';
import { d, Err, Kpis, money, PageTitle, useAction, useApi } from '../hooks';
import { opts, PAY_METHOD, PROPERTY_TYPE, TXN_STATUS, TXN_TYPE } from '../labels';

function received(txn: any) {
  return Number(txn.collected_amount || 0) || (txn.payment_status === 'collected' ? Number(txn.commission_amount || 0) : 0);
}

export function TransactionsPage() {
  const { me } = useMe();
  const manage = isManager(me);
  const canCreate = manage || me?.role === 'sales_agent' || me?.role === 'telesales';
  const [type, setType] = useState('');
  const [status, setStatus] = useState<string>();
  const params = new URLSearchParams();
  if (status) params.set('status', status);
  if (type) params.set('type', type);
  const { data, error, loading, reload } = useApi<any>('/api/transactions' + (params.size ? '?' + params : ''));
  const { run, busy } = useAction();
  const [adding, setAdding] = useState(false);
  const [open, setOpen] = useState<any | null>(null);
  const s = data?.summary || {};
  return (
    <>
      <PageTitle title={t('العمليات والعمولات')} sub={t('إدارة كل العمليات: البيع، الإيجار، العمولات، والموافقات')}
        extra={canCreate && <Button type="primary" icon={<PlusOutlined />} onClick={() => setAdding(true)}>{t('صفقة جديدة')}</Button>} />
      <Err error={error} />
      <Kpis loading={loading} items={[
        [t('عدد الصفقات'), s.total_count], [t('قيمة الصفقات المعتمدة'), money(s.total_amount)],
        [t('العمولات المعتمدة'), money(s.total_commission)], [t('مستنية موافقة'), s.pending_count],
        [t('المحصّل من العمولة'), money(s.total_collected)], [t('المتبقي من العمولة'), money(s.outstanding)],
      ]} />
      <Space wrap style={{ marginBottom: 12 }}>
        <Segmented value={type} onChange={(v) => setType(v as string)}
          options={[{ value: '', label: t('الكل') }, { value: 'sale', label: t('بيع') }, { value: 'rent', label: t('إيجار') }]} />
        <Select allowClear placeholder={t('كل الحالات')} style={{ width: 170 }} value={status} onChange={setStatus} options={opts(TXN_STATUS)} />
      </Space>
      <Table rowKey="id" loading={loading} dataSource={data?.transactions || []} scroll={{ x: 1060 }}
        onRow={(r: any) => ({ onClick: (e) => { if (!(e.target as HTMLElement).closest('button')) setOpen(r); }, style: { cursor: 'pointer' } })}
        columns={[
          { title: t('التاريخ'), render: (_, r: any) => d(r.contract_date || r.created_at) },
          { title: t('العقار'), render: (_, r: any) => r.listings?.title || r.property_title || '—' },
          { title: t('المالك'), render: (_, r: any) => r.owners?.name || (r.party_role === 'owner' ? r.party_name : '') || '—' },
          { title: t('المشتري/المستأجر'), render: (_, r: any) => r.leads?.name || r.party2_name || '—' },
          { title: t('النوع'), dataIndex: 'type', render: (v) => TXN_TYPE[v] || v },
          { title: t('المبلغ'), dataIndex: 'amount', render: money },
          { title: t('العمولة'), dataIndex: 'commission_amount', render: money },
          { title: t('المحصّل من العمولة'), render: (_, r: any) => r.status === 'cancelled' ? '—' : money(received(r)) },
          { title: t('الحالة'), dataIndex: 'status', render: (v) => <Tag color={TXN_STATUS[v]?.color}>{TXN_STATUS[v]?.label || v}</Tag> },
          {
            title: '', width: 110, render: (_, r: any) => <Space>
              {manage && r.status === 'pending' && (
                <Popconfirm title={t('نوافق على الصفقة؟')} okText={t('موافقة')} cancelText={t('لأ')}
                  onConfirm={() => run(() => api(`/api/transactions/${r.id}/approve`, { method: 'POST' }), t('اتوافق عليها ✅'), reload)}>
                  <Button disabled={busy} size="small" type="text" icon={<CheckOutlined />} title={t('موافقة')} />
                </Popconfirm>
              )}
              {manage && !received(r) && <Popconfirm title={t('نمسح الصفقة؟')} okText={t('مسح')} cancelText={t('لأ')}
                onConfirm={() => run(() => api(`/api/transactions/${r.id}`, { method: 'DELETE' }), t('اتمسحت'), reload)}>
                <Button size="small" type="text" danger icon={<DeleteOutlined />} />
              </Popconfirm>}
            </Space>,
          },
        ]} />
      {adding && <TxnForm open onClose={() => setAdding(false)} onDone={reload} />}
      {open && <TxnDrawer key={open.id} txn={open} onClose={() => setOpen(null)} onDone={() => { reload(); setOpen(null); }} />}
    </>
  );
}

function TxnForm({ open, onClose, onDone }: { open: boolean; onClose: () => void; onDone: () => void }) {
  const [form] = Form.useForm();
  const [requestKey] = useState(() => crypto.randomUUID());
  const { run, busy } = useAction();
  const leads = useApi<any>(open ? '/api/leads?per_page=200' : null);
  const listings = useApi<any>(open ? '/api/listings?per_page=2000' : null);
  const ext = useApi<any>(open ? '/api/external-sales' : null);
  const P = PROPERTY_TYPE;
  const roles = [{ value: 'owner', label: t('مالك') }, { value: 'buyer', label: t('مشتري') }, { value: 'tenant', label: t('مستأجر') }, { value: 'landlord', label: t('مؤجّر') }];
  return (
    <Modal title={t('عملية جديدة')} open={open} onCancel={onClose} okText={t('حفظ')} cancelText={t('إلغاء')} confirmLoading={busy} destroyOnHidden width={820}
      onOk={() => form.validateFields().then((v) => run(() => api('/api/transactions', { method: 'POST', body: { ...v, request_key: requestKey } }), t('العملية اتضافت ✅'), () => { form.resetFields(); onDone(); onClose(); }))}>
      <Form form={form} layout="vertical" initialValues={{ type: 'sale', commission_rate: 2 }}>
        <Tabs items={[
          { key: 'b', label: t('الأساسيات'), forceRender: true, children: <Row gutter={12}>
            <Col xs={24} sm={12} md={8}><Form.Item name="type" label={t('نوع العملية')}><Select options={opts(TXN_TYPE)} /></Form.Item></Col>
            <Col xs={24} sm={12} md={8}><Form.Item name="amount" label={t('المبلغ (د.إ)')} rules={[{ required: true }]}><InputNumber min={0.01} precision={2} style={{ width: '100%' }} /></Form.Item></Col>
            <Col xs={24} sm={12} md={8}><Form.Item name="commission_rate" label={t('نسبة العمولة %')}><InputNumber min={0} max={100} precision={2} style={{ width: '100%' }} /></Form.Item></Col>
            <Col xs={24} sm={12}><Form.Item name="contract_date" label={t('تاريخ العقد')}><Input type="date" /></Form.Item></Col>
            <Col xs={24} sm={12}><Form.Item name="due_date" label={t('تاريخ الاستحقاق')}><Input type="date" /></Form.Item></Col>
            <Col xs={24} sm={12}><Form.Item name="listing_id" label={t('العقار (من المخزون)')}><Select allowClear showSearch optionFilterProp="label" options={(listings.data?.listings || []).map((l: any) => ({ value: l.id, label: `${l.title} · ${l.reference_number || ''}` }))} /></Form.Item></Col>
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
  due: { label: t('مادفعش'), color: 'red' }, partial: { label: t('دفع جزء'), color: 'gold' }, collected: { label: t('دفع كله'), color: 'green' },
  overdue: { label: t('متأخر'), color: 'red' }, cancelled: TXN_STATUS.cancelled,
};

/** تفاصيل الصفقة + تحصيل دفعة + تغيير الحالة. */
function TxnDrawer({ txn, onClose, onDone }: { txn: any | null; onClose: () => void; onDone: () => void }) {
  const { run, busy } = useAction();
  const { me } = useMe();
  const manage = isManager(me);
  const [amount, setAmount] = useState<number | null>(null);
  const [requestKey] = useState(() => crypto.randomUUID());
  const [date, setDate] = useState('');
  if (!txn) return <Drawer open={false} />;
  const collected = received(txn);
  const commission = Number(txn.commission_amount || 0);
  const remaining = Math.max(0, Math.round((commission - collected) * 100) / 100);
  const active = txn.status === 'approved' || txn.status === 'completed';
  const payment = txn.status === 'cancelled' ? 'cancelled' : txn.payment_status || 'due';
  const total = Number(txn.amount || 0);
  return (
    <Drawer open={!!txn} onClose={onClose} width={520} title={txn.listings?.title || txn.property_title || t('عملية')}>
      <Descriptions column={1} bordered size="small">
        <Descriptions.Item label={t('النوع')}>{TXN_TYPE[txn.type] || txn.type}</Descriptions.Item>
        <Descriptions.Item label={t('العميل')}>{txn.leads?.name || txn.party_name || '—'}</Descriptions.Item>
        <Descriptions.Item label={t('المبلغ')}>{money(total)}</Descriptions.Item>
        <Descriptions.Item label={t('العمولة')}>{money(txn.commission_amount)}</Descriptions.Item>
        <Descriptions.Item label={t('الحالة')}>{TXN_STATUS[txn.status]?.label}</Descriptions.Item>
        <Descriptions.Item label={t('المحصّل من العمولة')}>{t('{0} من {1}', money(collected), money(commission))}</Descriptions.Item>
        {active && <Descriptions.Item label={t('المتبقي من العمولة')}>{money(remaining)}</Descriptions.Item>}
        <Descriptions.Item label={t('حالة الدفع')}><Tag color={PAYMENT[payment]?.color}>{PAYMENT[payment]?.label || payment}</Tag></Descriptions.Item>
        <Descriptions.Item label={t('تاريخ العقد')}>{d(txn.contract_date)}</Descriptions.Item>
        {collected > 0 && <Descriptions.Item label={t('سجل التحصيل')}>
          {(txn.collection_history?.length ? txn.collection_history : [{ amount: collected, date: txn.collected_date }]).map(
            (item: any, i: number) => <div key={i}>{d(item.date)} · {money(item.amount)}</div>)}
        </Descriptions.Item>}
        <Descriptions.Item label={t('تاريخ الاستحقاق')}>{d(txn.due_date)}</Descriptions.Item>
        <Descriptions.Item label={t('اتعملت')}>{d(txn.created_at)}</Descriptions.Item>
        {txn.notes && <Descriptions.Item label={t('ملاحظات')}>{txn.notes}</Descriptions.Item>}
      </Descriptions>
      {manage && txn.status !== 'cancelled' && <Space wrap style={{ marginTop: 16 }}>
        {txn.status === 'pending' && <Button loading={busy} onClick={() => run(
          () => api(`/api/transactions/${txn.id}/approve`, { method: 'POST' }), t('اتوافق عليها ✅'), onDone)}>{t('موافقة')}</Button>}
        {txn.status === 'approved' && <Button loading={busy} onClick={() => run(
          () => api(`/api/transactions/${txn.id}`, { method: 'PATCH', body: { status: 'completed', finance_revision: txn.finance_revision } }), t('اتحدّثت ✅'), onDone)}>{t('مكتملة')}</Button>}
        <Popconfirm title={t('إلغاء الصفقة يستبعدها من الحسابات ويحفظ سجل التحصيل. هل تستمر؟')} okText={t('إلغاء الصفقة')} cancelText={t('لأ')}
          onConfirm={() => run(() => api(`/api/transactions/${txn.id}`, { method: 'PATCH', body: { status: 'cancelled', finance_revision: txn.finance_revision } }), t('اتحدّثت ✅'), onDone)}>
          <Button danger disabled={busy}>{t('إلغاء الصفقة')}</Button>
        </Popconfirm>
      </Space>}
      {active && remaining > 0 && (manage || me?.role === 'accountant') && <div style={{ marginTop: 16 }}>
        <b>{t('تحصيل دفعة')}</b>
        <Input type="date" aria-label={t('تاريخ التحصيل')} value={date} onChange={e => setDate(e.target.value)} />
        <Space.Compact style={{ width: '100%', marginTop: 6 }}>
          <InputNumber min={0.01} precision={2} value={amount} onChange={setAmount} placeholder={t('المبلغ اللي اتدفع')} style={{ width: '100%' }} />
          <Button type="primary" loading={busy} disabled={!amount || amount > remaining} onClick={() => run(() => api(`/api/transactions/${txn.id}/collect`, {
            method: 'POST', body: { amount, add_to_previous: true, expected_collected: collected, request_key: requestKey, collected_date: date || undefined },
          }), t('الدفعة اتسجّلت ✅'), () => { setAmount(null); onDone(); })}>{t('سجّل')}</Button>
        </Space.Compact>
      </div>}
    </Drawer>
  );
}
