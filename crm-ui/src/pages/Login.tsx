import { t } from '../i18n';
import { useLogin } from '@refinedev/core';
import { Button, Card, Form, Input, Typography } from 'antd';

export function LoginPage() {
  const { mutate: login, isPending } = useLogin<{ email: string; password: string }>();
  return (
    <main style={{ minHeight: '100vh', display: 'grid', placeItems: 'center', padding: 16,
      background: 'radial-gradient(circle at 30% 20%, #1E3A8A55, transparent 50%), #0A0F1F' }}>
      <Card style={{ width: '100%', maxWidth: 380 }}>
        <div style={{ textAlign: 'center', marginBottom: 24 }}>
          <img src={`${import.meta.env.BASE_URL}logo.png`} alt={t('الصائب')} style={{ width: 64, height: 64 }} />
          <Typography.Title level={1} style={{ margin: '12px 0 4px', fontSize: 24 }}>{t('الصائب CRM')}</Typography.Title>
          <Typography.Text type="secondary">{t('سجّل دخولك عشان تكمّل')}</Typography.Text>
        </div>
        <Form layout="vertical" onFinish={(v) => login(v)} requiredMark>
          <Form.Item name="email" label={t('الإيميل')} rules={[{ required: true, type: 'email', message: t('اكتب إيميل صحيح') }]}>
            <Input size="large" dir="ltr" type="email" inputMode="email" autoComplete="username" aria-required="true" />
          </Form.Item>
          <Form.Item name="password" label={t('الباسورد')} rules={[{ required: true, message: t('اكتب الباسورد') }]}>
            <Input.Password size="large" dir="ltr" autoComplete="current-password" aria-required="true"
              iconRender={(v) => <span role="button" tabIndex={0} aria-label={v ? t('إخفاء الباسورد') : t('إظهار الباسورد')}
                onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); (e.currentTarget as HTMLElement).click(); } }}
                style={{ cursor: 'pointer' }}>{v ? '🙈' : '👁'}</span>} />
          </Form.Item>
          <Button type="primary" htmlType="submit" size="large" block loading={isPending}>{t('دخول')}</Button>
        </Form>
      </Card>
    </main>
  );
}
