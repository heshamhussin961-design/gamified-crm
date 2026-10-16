import { t } from '../i18n';
import { useState } from 'react';
import { Alert, App, Button, Col, DatePicker, Empty, Form, Input, InputNumber, List, Popconfirm, Progress, Row, Select, Space, Tabs, Typography, Upload } from 'antd';
import { DeleteOutlined, DownloadOutlined, FileOutlined, UploadOutlined } from '@ant-design/icons';
import dayjs from 'dayjs';
import { api, apiUpload } from '../api';
import { ago, useAction, useApi } from '../hooks';

async function upload(fd: FormData, url = '/api/documents') {
  return apiUpload(url, fd);
}

/** تنزيل مستند: الرابط الموقّع اللي /api/documents رجّعه (الأونر أو أدمن موافَق عليه) بيتفتح على طول؛
 *  غير كده طلب موافقة من الأونر، ولو اتوافق عليه السيرفر بيرجّع file_url. */
export async function downloadDocument(doc: any, message: { info: (s: string) => unknown; error: (s: string) => unknown }) {
  if (doc.file_url) { window.open(doc.file_url, '_blank'); return; }
  try {
    const r = await api<any>(`/api/documents/${doc.id}/request-download`, { method: 'POST', raw: true });
    if (r.data?.file_url) window.open(r.data.file_url, '_blank');
    else message.info(r.message || t('الطلب اتبعت للمالك للموافقة'));
  } catch (e: any) { message.error(e.message); }
}

const DOC_CAT: Record<string, string> = { contract: t('عقد'), id: t('هوية'), passport: t('جواز'), visa: t('إقامة'), invoice: t('فاتورة'), proposal: t('عرض سعر'), other: t('أخرى') };

/** مستندات مربوطة بليد أو موظف: رفع، تحميل، مسح. */
export function Documents({ entityType, entityId }: { entityType: string; entityId: string }) {
  const { data, reload, loading } = useApi<any>(`/api/documents?entity_type=${entityType}&entity_id=${entityId}`);
  const { run, busy } = useAction();
  const { message } = App.useApp();
  const [cat, setCat] = useState('other');
  const docs: any[] = data?.documents || [];
  return (
    <>
      <Space wrap style={{ marginBottom: 12 }}>
        <Select value={cat} onChange={setCat} style={{ width: 140 }} options={Object.entries(DOC_CAT).map(([value, label]) => ({ value, label }))} />
        <Upload showUploadList={false} beforeUpload={(f) => {
          run(async () => {
            const fd = new FormData();
            fd.append('file', f); fd.append('title', f.name); fd.append('category', cat);
            fd.append('entity_type', entityType); fd.append('entity_id', entityId);
            await upload(fd);
          }, t('الملف اترفع ✅'), reload);
          return false;
        }}>
          <Button icon={<UploadOutlined />} loading={busy}>{t('ارفع ملف')}</Button>
        </Upload>
      </Space>
      <List loading={loading} dataSource={docs} locale={{ emptyText: <Empty description={t('مفيش ملفات')} image={Empty.PRESENTED_IMAGE_SIMPLE} /> }}
        renderItem={(d: any) => (
          <List.Item actions={[
            // السيرفر بيشيل file_url ومبيحطّش download_locked لغير الأونر والأدمن — المسار هيرفضهم، فمنعرضش الزرار
            (d.file_url || d.download_locked) && <Button key="d" type="text" icon={<DownloadOutlined />} onClick={() => downloadDocument(d, message)} />,
            <Popconfirm key="x" title={t('نمسح الملف؟')} okText={t('مسح')} cancelText={t('لأ')}
              onConfirm={() => run(() => api(`/api/documents/${d.id}`, { method: 'DELETE' }), t('اتمسح'), reload)}>
              <Button type="text" danger icon={<DeleteOutlined />} />
            </Popconfirm>,
          ].filter(Boolean)}>
            <List.Item.Meta avatar={<FileOutlined style={{ fontSize: 20 }} />} title={d.title || d.file_name}
              description={`${DOC_CAT[d.category] || d.category || ''} · ${ago(d.created_at)}`} />
          </List.Item>
        )} />
    </>
  );
}

const PR_GROUPS: [string, [string, string, 'text' | 'date' | 'number' | 'select', string[]?][]][] = [
  [t('البيانات الشخصية'), [
    ['date_of_birth', t('تاريخ الميلاد'), 'date'], ['nationality', t('الجنسية'), 'text'], ['gender', t('النوع'), 'select', [t('ذكر'), t('أنثى')]],
    ['marital_status', t('الحالة الاجتماعية'), 'select', [t('أعزب'), t('متزوج'), t('مطلق'), t('أرمل')]], ['address', t('العنوان'), 'text'],
    ['personal_email', t('إيميل شخصي'), 'text'],
  ]],
  [t('الطوارئ'), [['emergency_name', t('اسم للطوارئ'), 'text'], ['emergency_phone', t('رقمه'), 'text'], ['emergency_relation', t('صلة القرابة'), 'text']]],
  [t('الأوراق الرسمية'), [
    ['passport_no', t('رقم الجواز'), 'text'], ['passport_country', t('بلد الجواز'), 'text'], ['passport_issue', t('إصدار الجواز'), 'date'],
    ['passport_expiry', t('انتهاء الجواز'), 'date'], ['emirates_id_no', t('رقم الهوية الإماراتية'), 'text'], ['emirates_id_expiry', t('انتهاء الهوية'), 'date'],
    ['visa_no', t('رقم الإقامة'), 'text'], ['visa_type', t('نوع الإقامة'), 'text'], ['visa_expiry', t('انتهاء الإقامة'), 'date'],
    ['labour_card_no', t('رقم بطاقة العمل'), 'text'], ['labour_card_expiry', t('انتهاء بطاقة العمل'), 'date'],
  ]],
  [t('العقد والمالية'), [
    ['hire_date', t('تاريخ التعيين'), 'date'], ['contract_type', t('نوع العقد'), 'text'], ['contract_expiry', t('انتهاء العقد'), 'date'],
    ['basic_salary', t('الراتب الأساسي'), 'number'], ['allowances', t('البدلات'), 'number'], ['commission_pct', t('نسبة العمولة %'), 'number'],
    ['bank_name', t('البنك'), 'text'], ['iban', 'IBAN', 'text'], ['account_holder', t('صاحب الحساب'), 'text'],
    ['monthly_income', t('الدخل الشهري'), 'number'], ['employer_name', t('جهة العمل'), 'text'], ['credit_note', t('ملاحظة ائتمان'), 'text'],
  ]],
  [t('ملاحظات'), [['notes', t('ملاحظات'), 'text']]],
];

/** الملف الشخصي (موظف أو ليد): حقول + مستندات. السيرفر بيحدد إيه اللي يتعدّل. */
export function PersonalRecord({ type, id }: { type: 'employee' | 'lead'; id: string }) {
  const { data, error, loading, reload } = useApi<any>(`/api/personal-records/${type}/${id}`);
  const { run, busy } = useAction();
  const [form] = Form.useForm();
  const editable = new Set<string>(data?.editable_fields || []);
  const rec = data?.record || {};
  const c = data?.completeness;
  if (error) return <Alert type="error" message={error} />;
  if (loading && !data) return null;
  const init = Object.fromEntries(Object.entries(rec).map(([k, v]) => [k, typeof v === 'string' && /^\d{4}-\d{2}-\d{2}/.test(v) ? dayjs(v) : v]));
  return (
    <Tabs items={[
      {
        key: 'f', label: t('البيانات'), children: (
          <>
            {c && <Progress percent={Math.round((c.filled / Math.max(1, c.total)) * 100)} format={() => `${c.filled}/${c.total}`} style={{ marginBottom: 12 }} />}
            <Form form={form} layout="vertical" initialValues={init} disabled={!data?.can_edit}
              onFinish={(v) => run(() => api(`/api/personal-records/${type}/${id}`, {
                method: 'PUT',
                body: Object.fromEntries(Object.entries(v).filter(([k]) => editable.has(k)).map(([k, x]) => [k, dayjs.isDayjs(x) ? x.format('YYYY-MM-DD') : x ?? null])),
              }), t('اتحفظ ✅'), reload)}>
              {PR_GROUPS.map(([g, fields]) => {
                const shown = fields.filter(([k]) => editable.has(k) || rec[k] != null);
                if (!shown.length) return null;
                return (
                  <div key={g}>
                    <Typography.Title level={5} style={{ marginTop: 8 }}>{g}</Typography.Title>
                    <Row gutter={12}>
                      {shown.map(([k, label, kind, options]) => (
                        <Col xs={24} md={12} key={k}>
                          <Form.Item name={k} label={label}>
                            {kind === 'date' ? <DatePicker style={{ width: '100%' }} disabled={!editable.has(k)} />
                              : kind === 'number' ? <InputNumber style={{ width: '100%' }} disabled={!editable.has(k)} />
                                : kind === 'select' ? <Select allowClear options={(options || []).map((o) => ({ value: o, label: o }))} disabled={!editable.has(k)} />
                                  : <Input disabled={!editable.has(k)} />}
                          </Form.Item>
                        </Col>
                      ))}
                    </Row>
                  </div>
                );
              })}
              {data?.can_edit && <Button type="primary" htmlType="submit" loading={busy}>{t('حفظ')}</Button>}
            </Form>
          </>
        ),
      },
      { key: 'd', label: t('المستندات'), children: <Documents entityType={type} entityId={id} /> },
    ]} />
  );
}
