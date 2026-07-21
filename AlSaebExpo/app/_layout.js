import { useEffect, useState } from 'react';
import { View, ActivityIndicator, I18nManager } from 'react-native';
import { Stack } from 'expo-router';
import { Session } from '../lib/session';
import { COLORS } from '../lib/api';

// فرض اتجاه من اليمين لليسار (عربي)
try { I18nManager.allowRTL(true); I18nManager.forceRTL(true); } catch {}

export default function RootLayout() {
  const [ready, setReady] = useState(false);

  useEffect(() => {
    Session.init().then(() => setReady(true));
  }, []);

  if (!ready) {
    return (
      <View style={{ flex: 1, backgroundColor: COLORS.navy, justifyContent: 'center', alignItems: 'center' }}>
        <ActivityIndicator color={COLORS.gold} size="large" />
      </View>
    );
  }

  return (
    <Stack screenOptions={{
      headerStyle: { backgroundColor: COLORS.navy },
      headerTintColor: '#fff',
      contentStyle: { backgroundColor: COLORS.bg },
    }}>
      <Stack.Screen name="index" options={{ headerShown: false }} />
      <Stack.Screen name="home" options={{ headerShown: false }} />
      <Stack.Screen name="lead/[id]" options={{ title: 'تفاصيل العميل' }} />
      <Stack.Screen name="add-lead" options={{ title: 'عميل جديد' }} />
      <Stack.Screen name="notifications" options={{ title: 'الإشعارات' }} />
    </Stack>
  );
}
