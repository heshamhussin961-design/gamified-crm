import { useEffect, useState } from 'react';
import { Alert, App, Button, Form, Select, Space } from 'antd';
import { api } from '../api';
import { t } from '../i18n';
import { downloadDocument } from './Records';
import type { ChatAction } from './ChatAccountAction';

export function ChatContractAction({ action, onBusy, onCompleted }: { action: ChatAction; onBusy: (v: boolean) => void; onCompleted: () => Promise<void> }) {
  const [current, setCurrent] = useState<any>(action), [busy, setBusy] = useState(false), [error, setError] = useState('');
  const { message } = App.useApp();
  async function refresh() { const r = await api<any>(`/api/agent/chat-actions/${action.id}`); setCurrent(r); setError(''); }
  useEffect(() => { refresh().catch(e => setError(e.message)); }, [action.id]);
  async function submit(values: any) {
    setBusy(true); onBusy(true); setError('');
    try { setCurrent(await api<any>(`/api/agent/chat-actions/${action.id}`, { method: 'POST', body: values })); await onCompleted(); }
    catch (e: any) { setError(e.message); }
    finally { setBusy(false); onBusy(false); }
  }
  return <div style={{ marginTop: 12 }}>
    <Alert type="info" showIcon message={t('مسودات فقط: ٥٠٪ من العمولة المحصلة قبل المصاريف، بدون راتب ثابت أو رقم الرخصة. لا توقيع ولا إرسال تلقائي.')} />
    {error && <Alert type="error" message={error} action={<Button onClick={() => refresh().catch(e => setError(e.message))}>{t('تحديث')}</Button>} />}
    {current.status === 'draft' && <Form layout="vertical" initialValues={{ contract_type: 'part_time' }} onFinish={submit}>
      <Form.Item name="employee_ids" label={t('الموظفون')} rules={[{ required: true }]}>
        <Select mode="multiple" optionFilterProp="label" options={(current.defaults?.employees || []).map((e: any) => ({ value: e.id, label: e.name }))} />
      </Form.Item>
      <Form.Item name="contract_type" label={t('نوع العقد')} rules={[{ required: true }]}><Select options={[
        { value: 'part_time', label: t('دوام جزئي') }, { value: 'freelance', label: t('عمل مستقل') },
      ]} /></Form.Item>
      <Button type="primary" htmlType="submit" loading={busy}>{t('إنشاء وحفظ مسودات العقود')}</Button>
    </Form>}
    {current.status === 'succeeded' && <Space direction="vertical" style={{ marginTop: 12 }}>
      <Alert type="success" message={t('اتحفظت مسودات العقود في ملفات الموظفين؛ لم يتم التوقيع أو الإرسال')} />
      {(current.result?.documents || []).map((d: any) => <Button key={d.id} onClick={async () => {
        try {
          const r = await api<any>(`/api/documents?entity_type=employee&entity_id=${d.employee_id}&category=contract`);
          const doc = r.documents?.find((v: any) => v.id === d.id);
          if (!doc) throw new Error(t('المستند غير موجود'));
          await downloadDocument(doc, message);
        } catch (e: any) { message.error(e.message); }
      }}>{d.name} — PDF</Button>)}
    </Space>}
  </div>;
}
