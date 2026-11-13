import { Platform } from "react-native";
import * as SecureStore from "expo-secure-store";
import * as Device from "expo-device";
import * as Notifications from "expo-notifications";
import Constants from "expo-constants";
import { DEMO } from "./domain";

export type PushStatus =
  "unsupported" | "permission" | "denied" | "ready" | "error";
const TOKEN_KEY = "saeb-push-device-token";
let currentToken: string | undefined;
let blocked = false;
let pending: Promise<unknown> = Promise.resolve();
export function beginPushSession() {
  blocked = false;
}
type Api = (path: string, body?: unknown, method?: string) => Promise<any>;
async function registerDeviceNow(
  api: Api,
  ask = false,
  nativeToken?: Notifications.DevicePushToken,
): Promise<PushStatus> {
  if (blocked) return "permission";
  if (DEMO || Platform.OS === "web" || !Device.isDevice) return "unsupported";
  if (Platform.OS === "android")
    await Notifications.setNotificationChannelAsync("alsaeb_leads", {
      name: "Al Saeb work updates",
      importance: Notifications.AndroidImportance.HIGH,
      sound: "default",
    });
  let p = await Notifications.getPermissionsAsync();
  if (!p.granted && ask && p.canAskAgain)
    p = await Notifications.requestPermissionsAsync();
  if (!p.granted) return p.canAskAgain ? "permission" : "denied";
  const token =
    Platform.OS === "android"
      ? String(
          (nativeToken || (await Notifications.getDevicePushTokenAsync())).data,
        )
      : (
          await Notifications.getExpoPushTokenAsync({
            projectId: Constants.expoConfig?.extra?.eas?.projectId,
            devicePushToken: nativeToken,
          })
        ).data;
  await api("/api/me/push-token", { token, platform: Platform.OS });
  const old = await SecureStore.getItemAsync(TOKEN_KEY);
  currentToken = token;
  await SecureStore.setItemAsync(TOKEN_KEY, token);
  if (old && old !== token)
    await api("/api/me/push-token", { token: old }, "DELETE");
  return "ready";
}
export function registerDevice(
  api: Api,
  ask = false,
  nativeToken?: Notifications.DevicePushToken,
): Promise<PushStatus> {
  const next = pending
    .catch(() => {})
    .then(() => registerDeviceNow(api, ask, nativeToken));
  pending = next;
  return next;
}
export async function testDevicePush(api: Api) {
  const token =
    currentToken ||
    (Platform.OS !== "web" ? await SecureStore.getItemAsync(TOKEN_KEY) : null);
  if (!token) throw new Error("Device not registered");
  return api("/api/me/push-test", { token });
}
export async function detachDevice(api: Api) {
  if (DEMO || Platform.OS === "web") return;
  blocked = true;
  await pending.catch(() => {});
  const token = currentToken || (await SecureStore.getItemAsync(TOKEN_KEY));
  if (token) await api("/api/me/push-token", { token }, "DELETE");
  currentToken = undefined;
  await SecureStore.deleteItemAsync(TOKEN_KEY);
  await Notifications.dismissAllNotificationsAsync();
  await Notifications.clearLastNotificationResponseAsync();
}
