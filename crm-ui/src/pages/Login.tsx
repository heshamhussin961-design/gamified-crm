import { companyBrand } from '../companyBrand';
import { t } from '../i18n';
import { useState } from 'react';
import { Alert, Button, Card, Form, Input, Typography } from 'antd';
import { authLogin, authMfa } from '../api';

/**
 * صفحة الدخول. مستقلة عن refine عن قصد: `main.tsx` بيفتحها لوحدها لما مفيش جلسة،
 * من غير ما يحمّل باقي التطبيق (تقرير المراجعة: أول تحميل كان تقيل).
 * الدخول الناجح = تحميل كامل للصفحة، فالتطبيق بيبدأ نضيف بالجلسة الجديدة.
 */
export function LoginPage() {
  const [step, setStep] = useState<'password' | 'code'>('password');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const done = () => window.location.assign(import.meta.env.BASE_URL);

  const submit = async (v: { email?: string; password?: string; code?: string }) => {
    setBusy(true);
    setErr('');
    try {
      if (step === 'password') {
        const r = await authLogin(v.email!, v.password!);
        if (r?.mfa_required) { setStep('code'); return; }
      } else {
        await authMfa(v.code!);
      }
      done();
    } catch (e: any) {
      setErr(e?.message || t('الإيميل أو الباسورد غلط'));
    } finally {
      setBusy(false);
    }
  };

  return (
    <main style={{ minHeight: '100vh', display: 'grid', placeItems: 'center', padding: 16,
      background: 'radial-gradient(circle at 30% 20%, #1E3A8A55, transparent 50%), #0A0F1F' }}>
      <Card style={{ width: '100%', maxWidth: 380 }}>
        <div style={{ textAlign: 'center', marginBottom: 24 }}>
          {companyBrand.logo_url && <img src={companyBrand.logo_url} alt={companyBrand.company_name} style={{ width: 64, height: 64, borderRadius: 14 }} />}
          <Typography.Title level={1} style={{ margin: '12px 0 4px', fontSize: 24 }}>{t('الصائب CRM')}</Typography.Title>
          <Typography.Text type="secondary">
            {step === 'code' ? t('اكتب الكود اللي في تطبيق التحقق') : t('سجّل دخولك عشان تكمّل')}
          </Typography.Text>
        </div>
        {err && <Alert type="error" showIcon message={err} style={{ marginBottom: 16 }} role="alert" />}
        <Form layout="vertical" onFinish={submit} requiredMark>
          {step === 'password' ? (
            <>
              <Form.Item name="email" label={t('الإيميل')} rules={[{ required: true, type: 'email', message: t('اكتب إيميل صحيح') }]}>
                <Input size="large" dir="ltr" type="email" inputMode="email" autoComplete="username" aria-required="true" />
              </Form.Item>
              <Form.Item name="password" label={t('الباسورد')} rules={[{ required: true, message: t('اكتب الباسورد') }]}>
                <Input.Password size="large" dir="ltr" autoComplete="current-password" aria-required="true"
                  iconRender={(v) => <span role="button" tabIndex={0} aria-label={v ? t('إخفاء الباسورد') : t('إظهار الباسورد')}
                    onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); (e.currentTarget as HTMLElement).click(); } }}
                    style={{ cursor: 'pointer' }}>{v ? '🙈' : '👁'}</span>} />
              </Form.Item>
            </>
          ) : (
            <Form.Item name="code" label={t('كود التحقق')} rules={[{ required: true, pattern: /^\d{6}$/, message: t('الكود ٦ أرقام') }]}>
              <Input size="large" dir="ltr" inputMode="numeric" autoComplete="one-time-code" maxLength={6} autoFocus aria-required="true" />
            </Form.Item>
          )}
          <Button type="primary" htmlType="submit" size="large" block loading={busy}>{step === 'code' ? t('تأكيد') : t('دخول')}</Button>
        </Form>
      </Card>
    </main>
  );
}
