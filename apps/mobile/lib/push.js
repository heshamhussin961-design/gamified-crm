import { Platform } from 'react-native';
import * as Notifications from 'expo-notifications';
import * as Device from 'expo-device';
import Constants from 'expo-constants';
import { Api, BASE_URL } from './api';
import { Session } from './session';

// إظهار الإشعار وهو التطبيق مفتوح
Notifications.setNotificationHandler({
  handleNotification: async () => ({
    shouldShowBanner: true,
    shouldShowList: true,
    shouldPlaySound: true,
    shouldSetBadge: true,
  }),
});

/* ══════════════════════════════════════════════════════════════════
 *  ⚠️ ليه فيه تبليغ للسيرفر في دالة تسجيل الإشعارات؟
 * ══════════════════════════════════════════════════════════════════
 *
 *  النسخة القديمة كانت `try { … } catch { return null }` وفيها ٦ نقط
 *  خروج صامتة. لما حسين قال «مجالوش إذن إشعار أصلاً»، مكانش فيه أي
 *  طريقة نعرف بيها **أنهي** نقطة وقفت: الجهاز؟ الإذن؟ الـprojectId؟
 *  الشبكة؟ صندوق أسود بالكامل.
 *
 *  وده مش عطل نظري: التسجيل بيحصل مرة واحدة عند فتح الشاشة، ولو فشل
 *  المستخدم مايعرفش — بيفضل شغّال شهور وهو فاكر إن الإشعارات جاية،
 *  والحقيقة إنها عمرها ما اتفعّلت.
 *
 *  `_report` بيبعت السبب لـ`/api/_clientlog` (مسار موجود ومحدود
 *  بمعدّل). ولو التبليغ نفسه فشل، بيتبلع — مبلّغ الأخطاء ما ينفعش
 *  يرمي أخطاء.
 * ══════════════════════════════════════════════════════════════════ */
function _report(stage, detail) {
  try {
    // نفس السبب اللي في api.js: من غير الهوية دي، السجل بيقول
    // «iPhone 17 فشل» ومحدش يعرف ده تليفون مين.
    const _h = { 'Content-Type': 'application/json' };
    try { if (Session.token) _h['Authorization'] = `Bearer ${Session.token}`; } catch {}
    fetch(`${BASE_URL}/api/_clientlog`, {
      method: 'POST',
      headers: _h,
      body: JSON.stringify({
        kind: 'push-register',
        stage,
        detail: String(detail ?? '').slice(0, 300),
        platform: Platform.OS,
        osVersion: Device.osVersion,
        model: Device.modelName,
        appOwnership: Constants.appOwnership,   // 'expo' = Expo Go
        at: new Date().toISOString(),
      }),
    }).catch(() => {});
  } catch { /* التبليغ ما يرميش */ }
}

// تسجيل الجهاز للإشعارات وإرسال التوكن للسيرفر.
// بيرجّع التوكن، أو null مع تبليغ بالسبب.
export async function registerForPush() {
  try {
    if (!Device.isDevice) {
      _report('not-a-device', 'محاكي — الإشعارات مش بتشتغل عليه');
      return null;
    }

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
    _report('permission-before', `${status} | canAskAgain=${existing.canAskAgain}`);

    if (status !== 'granted') {
      // ⚠️ `canAskAgain === false` معناها المستخدم رفض قبل كده، وiOS
      // **مش هيعرض النافذة تاني أبدًا**. الحل الوحيد: الإعدادات.
      // من غير التمييز ده، الشاشة بتفضل ساكتة والمستخدم مستني نافذة
      // مش جاية.
      if (existing.canAskAgain === false) {
        _report('permission-blocked', 'اترفض قبل كده — لازم من الإعدادات');
        return null;
      }
      const req = await Notifications.requestPermissionsAsync();
      status = req.status;
      _report('permission-after', status);
    }
    if (status !== 'granted') {
      _report('permission-denied', status);
      return null;
    }

    // ─── التوكن ───────────────────────────────────────────────
    //
    // توكن Expo مش توكن المنصة الأصلي: `getDevicePushTokenAsync()`
    // بيرجّع FCM على أندرويد وAPNs على iOS، والسيرفر بيبعت بـFirebase
    // اللي بيرفض الـAPNs. حاولنا نحل ده بـ`@react-native-firebase/
    // messaging` — وقع في البناء ٤ مرات (مش بيتجمّع مع Expo SDK 54).
    //
    // خدمة Expo بتوصّل لـAPNs أو FCM حسب الجهاز، من غير أي مكتبة
    // native. شكل التوكن `ExponentPushToken[…]`، والسيرفر بيفرّق بيه
    // بين المسارين (`firebase_client.send_push`).
    //
    // ⚠️ اتأكد حيًا (٣١/٨) إن خدمة Expo بتاعة الأندرويد باظت:
    // `Unable to retrieve the FCM server key... InvalidCredentials`
    // — مفتاح الربط القديم بين Expo وFirebase اتلغى من جوجل ومحتاج
    // إعادة رفع من لوحة Expo (خارج الكود ده). كل توكن Android شكله
    // `ExponentPushToken[…]` بقى **مايوصلش خالص** لحد ما ده يتظبط.
    //
    // الحل هنا: أندرويد بياخد توكن FCM الخام مباشرة (`getDevicePushTokenAsync`)
    // ويتخطّى خدمة Expo كليًا — نفس المسار اللي أثبتنا إنه شغّال فعلاً
    // (`firebase_client.send_fcm_push` على السيرفر، بمفتاح Firebase
    // بتاعنا احنا مش بتاع Expo). iOS يفضل على خدمة Expo لأنها مؤكدة
    // شغّالة له (الـAPNs bridging مش متاح من غير مكتبة native تانية
    // وقعت في البناء قبل كده).
    //
    // ⚠️ `projectId` إجباري لـgetExpoPushTokenAsync في SDK 51+ —
    // من غيره الدالة بترمي. مش مطلوب لمسار الأندرويد الخام.
    let token;
    if (Platform.OS === 'android') {
      const tokenData = await Notifications.getDevicePushTokenAsync();
      token = tokenData?.data;
    } else {
      const projectId =
        Constants?.expoConfig?.extra?.eas?.projectId ??
        Constants?.easConfig?.projectId;
      if (!projectId) {
        _report('no-project-id', JSON.stringify(Constants?.expoConfig?.extra));
        return null;
      }
      const tokenData = await Notifications.getExpoPushTokenAsync({ projectId });
      token = tokenData?.data;
    }
    if (!token) {
      _report('no-token', 'getDevicePushTokenAsync/getExpoPushTokenAsync رجّع فاضي');
      return null;
    }

    try {
      await Api.savePushToken(String(token));
      _report('saved', token.slice(0, 30));
    } catch (e) {
      // ⚠️ التوكن اتولّد بس ماوصلش السيرفر — الفرق ده مهم: الأول
      // مشكلة في الجهاز، والتاني مشكلة في الشبكة أو التوثيق.
      _report('save-failed', e?.message);
    }

    return token;
  } catch (e) {
    _report('threw', e?.message || String(e));
    return null;
  }
}
