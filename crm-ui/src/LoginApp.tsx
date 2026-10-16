import { App as AntdApp, ConfigProvider, theme } from 'antd';
import arEG from 'antd/locale/ar_EG';
import enUS from 'antd/locale/en_US';
import { dir, isEn } from './i18n';
import { cspNonce } from './csp';
import { LoginPage } from './pages/Login';

/** صفحة الدخول لوحدها — من غير refine والراوتر وباقي الشاشات. */
export default function LoginApp() {
  return (
    <ConfigProvider direction={dir} locale={isEn ? enUS : arEG} csp={{ nonce: cspNonce }}
      theme={{ algorithm: theme.darkAlgorithm,
        token: { colorPrimary: '#2563EB', colorBgBase: '#0A0F1F', colorBgContainer: '#0F172A', colorTextPlaceholder: 'rgba(226,232,240,.55)', borderRadius: 10,
          fontFamily: "'IBM Plex Sans Arabic', Tahoma, sans-serif" } }}>
      <AntdApp><LoginPage /></AntdApp>
    </ConfigProvider>
  );
}
