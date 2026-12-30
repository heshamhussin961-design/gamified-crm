import { useThemeMode } from '../theme';
import { MoonOutlined, SunOutlined } from '@ant-design/icons';
import { Artwork } from '../Artwork';
import { companyBrand } from '../companyBrand';
import { t, setLang, isEn } from '../i18n';
import { EyeOutlined, EyeInvisibleOutlined } from '@ant-design/icons';
import { useState } from 'react';
import { Alert, Button, Card, Form, Input, Typography } from 'antd';
import { authLogin, authMfa } from '../api';

/**
 * صفحة الدخول. مستقلة عن refine عن قصد: `main.tsx` بيفتحها لوحدها لما مفيش جلسة،
 * من غير ما يحمّل باقي التطبيق (تقرير المراجعة: أول تحميل كان تقيل).
 * الدخول الناجح = تحميل كامل للصفحة، فالتطبيق بيبدأ نضيف بالجلسة الجديدة.
 */
export function LoginPage() {
  const {mode,toggle}=useThemeMode();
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
    <main className="ws-login">
      <Button className="ws-appearance" type="text" onClick={toggle}
        aria-label={mode==='dark'?t('وضع فاتح'):t('وضع غامق')} icon={mode==='dark'?<SunOutlined/>:<MoonOutlined/>}/>
      <Button type="text" onClick={() => setLang(isEn ? 'ar' : 'en')} aria-label={isEn ? t('العربية') : 'English'}
        className="ws-language">{isEn ? t('ع') : 'EN'}</Button>
      <Card className="ws-signin">
        <div className="ws-intro">
          {companyBrand.logo_url && <img src={companyBrand.logo_url} alt={companyBrand.company_name} style={{ width: 64, height: 64, borderRadius: 14 }} />}
          <Typography.Title level={1}>{t('الصائب CRM')}</Typography.Title>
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
                    style={{ cursor: 'pointer' }}>{v ? <EyeInvisibleOutlined/> : <EyeOutlined/>}</span>} />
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
      <Artwork logo={companyBrand.logo_url}/>
    </main>
  );
}
