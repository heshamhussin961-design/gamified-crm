import { Platform } from 'react-native';
import * as Notifications from 'expo-notifications';
import * as Device from 'expo-device';
import Constants from 'expo-constants';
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

// تسجيل الجهاز للإشعارات وإرسال التوكن للسيرفر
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

    // ─── التوكن ───────────────────────────────────────────────
    //
    // ⚠️ ليه توكن Expo مش توكن المنصة الأصلي؟
    //
    // الكود القديم كان بينده `getDevicePushTokenAsync()` اللي بيرجّع
    // التوكن الأصلي: FCM على أندرويد ✅، وAPNs على iOS ❌ — والسيرفر
    // بيبعت بـFirebase اللي بيرفض توكن APNs.
    //
    // الحل الأول كان `@react-native-firebase/messaging` عشان يجيب
    // توكن FCM على iOS كمان. **وقع في البناء ٤ مرات**: المكتبة دي
    // مش بتتجمّع مع Expo SDK 54 (النواة المبنية مسبقًا) — ٣ تقارير
    // باگ مفتوحة في expo/expo و react-native-firebase.
    //
    // خدمة Expo بتحل ده من غير أي مكتبة native: بتاخد التوكن وتوصّله
    // لـAPNs أو FCM حسب الجهاز. الفوايد:
    //   • كود واحد للنظامين — مفيش فرع لكل منصة
    //   • بتشتغل في Expo Go — تقدر تجرّب من غير بناء أصلاً
    //   • صفر مكتبات native = صفر مشاكل ربط أو frameworks
    //
    // شكل التوكن: `ExponentPushToken[xxxxxxxx]` — والسيرفر بيفرّق
    // بيه بين المسارين (شوف `firebase_client.send_push`).
    //
    // ⚠️ `projectId` **إجباري** في SDK 51+. من غيره الدالة بترمي،
    // وبيبقى صعب تربط الخطأ بالسبب.
    const projectId =
      Constants?.expoConfig?.extra?.eas?.projectId ??
      Constants?.easConfig?.projectId;
    if (!projectId) return null;

    const tokenData = await Notifications.getExpoPushTokenAsync({ projectId });
    const token = tokenData?.data;
    if (!token) return null;

    try { await Api.savePushToken(String(token)); } catch { /* تجاهل */ }

    return token;
  } catch {
    return null;
  }
}
