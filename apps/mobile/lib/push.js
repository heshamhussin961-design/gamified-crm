import { Platform } from 'react-native';
import * as Notifications from 'expo-notifications';
import * as Device from 'expo-device';
import Constants from 'expo-constants';
import { ANDROID_CHANNEL } from './config';

// توكن الإشعارات — نفس منطق التطبيق القديم (archive/apps/mobile-expo-v1/lib/push.js):
// أندرويد بياخد توكن FCM الخام (خدمة Expo للأندرويد كانت باظت)،
// وiOS بياخد توكن Expo. السيرفر بيفرّق بينهم من شكل التوكن.
export async function getPushToken() {
  try {
    if (!Device.isDevice) return null;
    if (Platform.OS === 'android') {
      await Notifications.setNotificationChannelAsync(ANDROID_CHANNEL, {
        name: 'CRM', importance: Notifications.AndroidImportance.HIGH, sound: 'default',
      });
    }
    let { status, canAskAgain } = await Notifications.getPermissionsAsync();
    if (status !== 'granted' && canAskAgain !== false) {
      status = (await Notifications.requestPermissionsAsync()).status;
    }
    if (status !== 'granted') return null;
    if (Platform.OS === 'android') return (await Notifications.getDevicePushTokenAsync())?.data || null;
    const projectId = Constants?.expoConfig?.extra?.eas?.projectId ?? Constants?.easConfig?.projectId;
    if (!projectId) return null;
    return (await Notifications.getExpoPushTokenAsync({ projectId }))?.data || null;
  } catch {
    return null;
  }
}
