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

    // ─── التوكن ───────────────────────────────────────────────
    //
    // ⚠️ السيرفر بيبعت بـFirebase Admin (`firebase_client.send_fcm_push`
    // → `messaging.Message(token=…)`) — وده **بيطلب توكن FCM** ويرفض
    // أي حاجة تانية بـ`Invalid registration token`.
    //
    // `getDevicePushTokenAsync()` بيرجّع التوكن **الأصلي** بتاع
    // المنصة:
    //   • أندرويد → توكن FCM ✅  (ده اللي شغّال في الإنتاج دلوقتي)
    //   • iOS     → توكن APNs ❌  (Firebase بيرفضه)
    //
    // عشان كده iOS بياخد التوكن من Firebase نفسه. `messaging()`
    // بيرجّع توكن FCM على النظامين، بس **سايبين أندرويد زي ما هو**
    // عن قصد: هو شغّال ومتحقّق منه في الإنتاج (٤ أجهزة مسجّلة)،
    // ومفيش سبب نحطّه في طريق التغيير.
    let token;
    if (Platform.OS === 'ios') {
      // الاستيراد جوّه الدالة مش فوق: المكتبة native، والاستيراد
      // في أول الملف بيوقّع التطبيق في Expo Go (اللي مافيهوش الكود
      // الأصلي) قبل ما أي كود يشتغل.
      const messaging = require('@react-native-firebase/messaging').default;
      // لازم يتسجّل عند APNs الأول، وإلا `getToken` بيرمي
      await messaging().registerDeviceForRemoteMessages();
      token = await messaging().getToken();
    } else {
      const tokenData = await Notifications.getDevicePushTokenAsync();
      token = tokenData?.data;
    }
    if (!token) return null;

    try { await Api.savePushToken(String(token)); } catch { /* تجاهل */ }

    return token;
  } catch {
    return null;
  }
}
