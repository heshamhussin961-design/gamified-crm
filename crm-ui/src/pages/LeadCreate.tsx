import { t } from '../i18n';
import { Form, Input, Modal, Select } from 'antd';
import { api, SOURCE, STATUS } from '../api';
import { useAction } from '../hooks';
import { useEmployees } from './shared';

/** ليد جديد — نفس حقول الواجهة القديمة اللي لسه ليها معنى في برق. */
export function LeadCreate({ open, onClose, onDone }: { open: boolean; onClose: () => void; onDone: () => void }) {
  const [form] = Form.useForm();
  const { run, busy } = useAction();
  const emps = useEmployees();
  return (
    <Modal
      title={t('ليد جديد')} open={open} onCancel={onClose} okText={t('حفظ')} cancelText={t('إلغاء')} confirmLoading={busy}
      onOk={() => form.validateFields().then((v) => run(async () => {
        const r = await api<any>('/api/leads', { method: 'POST', body: v, raw: true });
        // رقم موجود قبل كده: السيرفر بيرجّع 200 بالليد القديم — مش «اتضاف»
        if (r.httpStatus !== 201) throw new Error(r.message || t('الرقم ده موجود قبل كده'));
      }, t('الليد اتضاف ✅'), () => { form.resetFields(); onDone(); onClose(); }))}
    >
      <Form form={form} layout="vertical" initialValues={{ source: 'manual', status: 'new' }}>
        <Form.Item name="name" label={t('الاسم')} rules={[{ required: true, message: t('الاسم مطلوب') }]}><Input /></Form.Item>
        <Form.Item name="phone" label={t('الموبايل (بكود الدولة)')} rules={[{ required: true, message: t('الرقم مطلوب') }]}>
          <Input dir="ltr" style={{ direction: 'ltr' }} placeholder="+9715xxxxxxxx" />
        </Form.Item>
        <Form.Item name="email" label={t('الإيميل')}><Input dir="ltr" style={{ direction: 'ltr' }} /></Form.Item>
        <Form.Item name="source" label={t('المصدر')}><Select options={Object.entries(SOURCE).map(([value, label]) => ({ value, label }))} /></Form.Item>
        <Form.Item name="status" label={t('الحالة')}><Select options={Object.entries(STATUS).map(([value, s]) => ({ value, label: s.label }))} /></Form.Item>
        <Form.Item name="assigned_to" label={t('المسؤول')}><Select allowClear options={emps.map((e) => ({ value: e.id, label: e.full_name }))} /></Form.Item>
        <Form.Item name="notes" label={t('ملاحظات')}><Input.TextArea autoSize={{ minRows: 2 }} /></Form.Item>
      </Form>
    </Modal>
  );
}
