import { Platform } from 'react-native';
import * as Notifications from 'expo-notifications';
import * as Device from 'expo-device';
import { Api } from './api';

// إظهار الإشعار وهو التطبيق مفتوح
Notifications.setNotificationHandler({
  handleNotification: async () => ({
    shouldShowBanner: true,
    shouldShowList: true,
    shouldPlaySound: true,
    shouldSetBadge: true,
  }),
});

// تسجيل الجهاز للإشعارات وإرسال توكن FCM للسيرفر
// (السيرفر بيستخدم Firebase مباشرة، فمحتاجين توكن FCM أصلي مش توكن Expo)
export async function registerForPush() {
  try {
    if (!Device.isDevice) return null; // المحاكي مش بيدعم

    if (Platform.OS === 'android') {
      // القناة لازم تطابق channel_id في السيرفر (alsaeb_leads)
      await Notifications.setNotificationChannelAsync('alsaeb_leads', {
        name: 'AlSaeb CRM',
        importance: Notifications.AndroidImportance.HIGH,
        vibrationPattern: [0, 250, 250, 250],
        lightColor: '#D4AF37',
        sound: 'default',
      });
    }

    const existing = await Notifications.getPermissionsAsync();
    let status = existing.status;
    if (status !== 'granted') {
      const req = await Notifications.requestPermissionsAsync();
      status = req.status;
    }
    if (status !== 'granted') return null;

    // توكن FCM الأصلي (مش توكن Expo) — عشان يطابق السيرفر
    const tokenData = await Notifications.getDevicePushTokenAsync();
    const token = tokenData?.data;
    if (!token) return null;

    try { await Api.savePushToken(String(token)); } catch { /* تجاهل */ }

    return token;
  } catch {
    return null;
  }
}
