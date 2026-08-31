import { useEffect, useState } from 'react';
import { View, ActivityIndicator, I18nManager, AppState } from 'react-native';
import * as Updates from 'expo-updates';
import { Stack } from 'expo-router';
import { Session } from '../lib/session';
import { PrefsProvider, usePrefs } from '../lib/prefs';
import { installCrashReporter } from '../lib/crash-reporter';

// ⚠️ لازم يتركّب قبل أي حاجة تانية — الهدف منه إنه يمسك الأخطاء
// اللي بتحصل وقت الإقلاع نفسه، وهي أصعب نوع نشخّصه من غيره.
installCrashReporter();

// اتجاه من اليمين لليسار (عربي) — بيتغير من الإعدادات
try { I18nManager.allowRTL(true); I18nManager.forceRTL(true); } catch {}

function Nav() {
  const { theme, t, ready } = usePrefs();
  const [sessionReady, setSessionReady] = useState(false);

  useEffect(() => { Session.init().then(() => setSessionReady(true)); }, []);

  // ═══════════════════════════════════════════════════════════
  //  التحديث الهوائي — الإصلاح يوصل التليفون من غير بناء جديد
  // ═══════════════════════════════════════════════════════════
  //
  //  ⚠️ ليه ده اتضاف: إصلاح تجديد التوكن (اللي كان بيطلّع «انتهت
  //  صلاحية الجلسة» للمندوبين) اتكتب واتنشر على السيرفر في دقايق —
  //  ومكانش يقدر يوصل ولا تليفون واحد من غير بناء APK جديد ورفعه
  //  وتنزيله على كل جهاز بإيده. الإصلاح جاهز والناس شغالة بالعطل.
  //
  //  `expo-updates` بيفحص عند فتح التطبيق (checkAutomatically في
  //  app.json). الحتة اللي تحت بتزوّد فحص تاني لما التطبيق يرجع من
  //  الخلفية — لأن المندوب بيسيب التطبيق مفتوح اليوم كله، فالفتحة
  //  الباردة ممكن تيجي بعد أيام.
  //
  //  ⚠️ **مافيش إعادة تشغيل إجبارية.** بنـ`fetch` بس، والتحديث
  //  بيشتغل في الفتحة الجاية. `reloadAsync` وسط شغل المندوب معناها
  //  إن ليد نص كتابته يضيع.
  useEffect(() => {
    // `isEnabled` بترجّع false في Expo Go ووضع التطوير — النداء
    // هناك بيرمي، والخطأ ده مالوش معنى.
    if (!Updates.isEnabled) return;
    let last = 0;
    const sub = AppState.addEventListener('change', (st) => {
      if (st !== 'active') return;
      const now = Date.now();
      if (now - last < 900000) return;   // مرة كل ربع ساعة على الأكتر
      last = now;
      Updates.checkForUpdateAsync()
        .then((r) => (r.isAvailable ? Updates.fetchUpdateAsync() : null))
        .catch(() => {});   // مفيش نت؟ الفحص الجاي هيتصرّف
    });
    return () => sub.remove();
  }, []);

  if (!ready || !sessionReady) {
    return (
      <View style={{ flex: 1, backgroundColor: theme.navy, justifyContent: 'center', alignItems: 'center' }}>
        <ActivityIndicator color={theme.gold} size="large" />
      </View>
    );
  }

  return (
    <Stack screenOptions={{
      headerStyle: { backgroundColor: theme.headerBg },
      headerTintColor: theme.headerTxt,
      contentStyle: { backgroundColor: theme.bg },
    }}>
      <Stack.Screen name="index" options={{ headerShown: false }} />
      <Stack.Screen name="home" options={{ headerShown: false }} />
      <Stack.Screen name="lead/[id]" options={{ title: t('leadDetails') }} />
      <Stack.Screen name="add-lead" options={{ title: t('addLead') }} />
      <Stack.Screen name="notifications" options={{ title: t('notifications') }} />
      <Stack.Screen name="chat/index" options={{ title: t('chat') }} />
      <Stack.Screen name="chat/[id]" options={{ title: t('chat') }} />
    </Stack>
  );
}

export default function RootLayout() {
  return (
    <PrefsProvider>
      <Nav />
    </PrefsProvider>
  );
}
