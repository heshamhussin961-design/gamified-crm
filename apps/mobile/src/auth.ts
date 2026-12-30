import { AppState, Platform } from "react-native";
import * as SecureStore from "expo-secure-store";
import { createClient, SupabaseClient } from "@supabase/supabase-js";
import { ORIGIN, ApiError, Language } from "./domain";
import { chunkedStorage } from "./secureStorage";
const memory = new Map<string, string>();
// The web preview keeps auth only in memory; native credentials use OS encrypted storage.
const store = chunkedStorage({
  async getItem(key: string) {
    return Platform.OS === "web"
      ? memory.get(key) || null
      : SecureStore.getItemAsync(key);
  },
  async setItem(key: string, value: string) {
    if (Platform.OS === "web") memory.set(key, value);
    else
      await SecureStore.setItemAsync(key, value, {
        keychainAccessible: SecureStore.WHEN_UNLOCKED_THIS_DEVICE_ONLY,
      });
  },
  async removeItem(key: string) {
    if (Platform.OS === "web") memory.delete(key);
    else await SecureStore.deleteItemAsync(key);
  },
});
let clientPromise: Promise<SupabaseClient> | undefined;
export async function readLanguage(): Promise<Language> {
  return (await store.getItem("saeb-language")) === "en" ? "en" : "ar";
}
export async function writeLanguage(language: Language) {
  await store.setItem("saeb-language", language);
}
export function authClient() {
  clientPromise ??= (async () => {
    const r = await fetch(ORIGIN + "/api/config");
    if (!r.ok) throw new ApiError(r.status);
    const c = await r.json();
    const u = new URL(c.supabase_url);
    if (u.protocol !== "https:" || typeof c.supabase_anon_key !== "string")
      throw new Error("Invalid public auth configuration");
    const client = createClient(u.origin, c.supabase_anon_key, {
      auth: {
        storage: store,
        storageKey: "alsaeb-native-v3",
        autoRefreshToken: true,
        persistSession: true,
        detectSessionInUrl: false,
      },
    });
    if (Platform.OS !== "web")
      AppState.addEventListener("change", (s) =>
        s === "active"
          ? client.auth.startAutoRefresh()
          : client.auth.stopAutoRefresh(),
      );
    return client;
  })().catch((e) => {
    clientPromise = undefined;
    throw e;
  });
  return clientPromise;
}
export async function deviceId() {
  let id = await store.getItem("saeb-device-v3");
  if (!id) {
    id =
      "staff-" +
      Date.now().toString(36) +
      "-" +
      Math.random().toString(36).slice(2);
    await store.setItem("saeb-device-v3", id);
  }
  return id;
}
export async function accessToken() {
  const { data, error } = await (await authClient()).auth.getSession();
  if (error) throw error;
  return data.session?.access_token;
}
export async function factorRequired() {
  const { data, error } = await (
    await authClient()
  ).auth.mfa.getAuthenticatorAssuranceLevel();
  if (error) throw error;
  return data.nextLevel === "aal2" && data.currentLevel !== "aal2";
}
export async function signIn(email: string, password: string) {
  const { error } = await (
    await authClient()
  ).auth.signInWithPassword({ email: email.trim(), password });
  if (error) throw new ApiError(401);
  return factorRequired();
}
export async function verifyCode(code: string) {
  const client = await authClient();
  const { data, error } = await client.auth.mfa.listFactors();
  if (error) throw error;
  const factor = data.totp.find((f) => f.status === "verified");
  if (!factor) throw new Error("Verified factor unavailable");
  const result = await client.auth.mfa.challengeAndVerify({
    factorId: factor.id,
    code,
  });
  if (result.error) throw new ApiError(401);
}
export async function signOut() {
  const client = await authClient();
  const { error } = await client.auth.signOut({ scope: "local" });
  if (error) throw error;
}
