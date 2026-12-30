import { ThemeModeProvider, useWorkspaceTheme } from './theme';
import { App as AntdApp, ConfigProvider } from 'antd';
import arEG from 'antd/locale/ar_EG';
import enUS from 'antd/locale/en_US';
import { dir, isEn } from './i18n';
import { cspNonce } from './csp';
import { LoginPage } from './pages/Login';

/** صفحة الدخول لوحدها — من غير refine والراوتر وباقي الشاشات. */
export default function LoginApp() {
  return <ThemeModeProvider><LoginForm /></ThemeModeProvider>;
}

function LoginForm() {
  const appearance = useWorkspaceTheme();
  return (
    <ConfigProvider direction={dir} locale={isEn ? enUS : arEG} csp={{ nonce: cspNonce }}
      theme={appearance}>
      <AntdApp><LoginPage /></AntdApp>
    </ConfigProvider>
  );
}
