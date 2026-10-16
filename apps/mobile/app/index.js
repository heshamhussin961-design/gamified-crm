import { useCallback, useEffect, useRef, useState } from 'react';
import { ActivityIndicator, BackHandler, Linking, Platform, Share, StatusBar, StyleSheet, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { WebView } from 'react-native-webview';
import * as Notifications from 'expo-notifications';
import * as Location from 'expo-location';
import { getPushToken } from '../lib/push';
import { ORIGIN, BG } from '../lib/config';

// التطبيق = الواجهة الجديدة نفسها (/app) جوّه WebView.
// أي تحديث بيترفع على السيرفر بيظهر في التطبيق فورًا — من غير متجر.
const HOME = `${ORIGIN}/app/`;

Notifications.setNotificationHandler({
  handleNotification: async () => ({
    shouldShowBanner: true, shouldShowList: true, shouldPlaySound: true, shouldSetBadge: false,
  }),
});

// لينك الإشعار ممكن يكون /admin#… (القديم) — أي حاجة مش تحت /app تفتح الرئيسية
function toAppUrl(u) {
  if (!u || typeof u !== 'string') return HOME;
  const path = u.startsWith(ORIGIN + '/') ? u.slice(ORIGIN.length) : u;
  return path.startsWith('/app') ? ORIGIN + path : HOME;
}

export default function Shell() {
  const web = useRef(null);
  const canBack = useRef(false);
  const token = useRef(null);
  const [url, setUrl] = useState(HOME);

  // توكن الإشعارات → الواجهة، وهي بتسجّله باسم المستخدم اللي داخل
  const pushTokenToWeb = useCallback(() => {
    if (!token.current || !web.current) return;
    const p = JSON.stringify({ token: token.current, platform: Platform.OS });
    web.current.injectJavaScript(`window.__nativePush=${p};window.dispatchEvent(new Event('nativepush'));true;`);
  }, []);

  useEffect(() => {
    getPushToken().then((t) => { token.current = t; pushTokenToWeb(); });
    // الحضور بيحتاج الموقع — الـWebView مابيطلبش الإذن لوحده
    Location.requestForegroundPermissionsAsync().catch(() => {});

    const open = (n) => {
      const u = toAppUrl(n?.request?.content?.data?.url);
      setUrl(u);
      web.current?.injectJavaScript(`location.href=${JSON.stringify(u)};true;`);
    };
    Notifications.getLastNotificationResponseAsync().then((r) => r && open(r.notification));
    const sub = Notifications.addNotificationResponseReceivedListener((r) => open(r.notification));
    return () => sub.remove();
  }, [pushTokenToWeb]);

  useEffect(() => {
    if (Platform.OS !== 'android') return;
    const sub = BackHandler.addEventListener('hardwareBackPress', () => {
      if (canBack.current) { web.current?.goBack(); return true; }
      return false;
    });
    return () => sub.remove();
  }, []);

  // لينكات برّه السيستم (واتساب، تليفون، مواقع تانية) تفتح في تطبيقها
  const onShouldStart = (req) => {
    if (req.isTopFrame === false) return true;
    // مقارنة الـorigin بالظبط — startsWith كانت بتعدّي al-saeb-crm.online.evil.com
    let same = false;
    try { same = new URL(req.url).origin === ORIGIN; } catch {}
    if (same || req.url.startsWith('about:') || req.url.startsWith('blob:') || req.url.startsWith('data:')) return true;
    Linking.openURL(req.url).catch(() => {});
    return false;
  };

  // تصدير CSV: الـWebView مابيعرفش ينزّل blob: — الواجهة بتبعت الملف هنا ويتفتح «مشاركة»
  // (حفظ على Drive، واتساب، إيميل…). من صفحات السيستم بس.
  const onMessage = (e) => {
    let same = false;
    try { same = new URL(e.nativeEvent.url).origin === ORIGIN; } catch {}
    if (!same) return;
    let m = null;
    try { m = JSON.parse(e.nativeEvent.data); } catch { return; }
    if (m?.type !== 'download' || typeof m.data !== 'string') return;
    Share.share({ title: String(m.name || ''), message: m.data.charCodeAt(0) === 0xfeff ? m.data.slice(1) : m.data }).catch(() => {});
  };

  return (
    <SafeAreaView style={styles.root} edges={['top', 'bottom']}>
      <StatusBar barStyle="light-content" backgroundColor={BG} />
      <WebView
        ref={web}
        source={{ uri: url }}
        style={styles.root}
        originWhitelist={['*']}
        onShouldStartLoadWithRequest={onShouldStart}
        onMessage={onMessage}
        onNavigationStateChange={(s) => { canBack.current = s.canGoBack; }}
        onLoadEnd={pushTokenToWeb}
        startInLoadingState
        renderLoading={() => <View style={styles.loading}><ActivityIndicator size="large" color="#3B82F6" /></View>}
        javaScriptEnabled
        domStorageEnabled
        sharedCookiesEnabled
        geolocationEnabled
        allowsBackForwardNavigationGestures
        allowsInlineMediaPlayback
        mediaCapturePermissionGrantStrategy="grant"
        pullToRefreshEnabled
        setSupportMultipleWindows={false}
        applicationNameForUserAgent="CRMApp/2"
        onContentProcessDidTerminate={() => web.current?.reload()}
        onRenderProcessGone={() => web.current?.reload()}
      />
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: BG },
  loading: { ...StyleSheet.absoluteFillObject, backgroundColor: BG, alignItems: 'center', justifyContent: 'center' },
});
