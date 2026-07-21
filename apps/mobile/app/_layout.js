import { useEffect, useState } from 'react';
import { View, ActivityIndicator, I18nManager } from 'react-native';
import { Stack } from 'expo-router';
import { Session } from '../lib/session';
import { PrefsProvider, usePrefs } from '../lib/prefs';

// اتجاه من اليمين لليسار (عربي) — بيتغير من الإعدادات
try { I18nManager.allowRTL(true); I18nManager.forceRTL(true); } catch {}

function Nav() {
  const { theme, t, ready } = usePrefs();
  const [sessionReady, setSessionReady] = useState(false);

  useEffect(() => { Session.init().then(() => setSessionReady(true)); }, []);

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
