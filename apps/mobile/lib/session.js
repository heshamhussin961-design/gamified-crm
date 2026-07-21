import AsyncStorage from '@react-native-async-storage/async-storage';

// تخزين التوكن وبيانات Supabase — نفس فكرة Session في التطبيق الأصلي
const K = {
  token: 'token',
  refresh: 'refresh',
  sbUrl: 'sb_url',
  sbKey: 'sb_key',
};

// كاش في الذاكرة عشان القراءة تبقى فورية
const mem = {};

export const Session = {
  async init() {
    for (const k of Object.values(K)) {
      mem[k] = await AsyncStorage.getItem(k);
    }
  },
  get token() { return mem[K.token]; },
  get refreshToken() { return mem[K.refresh]; },
  get supabaseUrl() { return mem[K.sbUrl]; },
  get supabaseKey() { return mem[K.sbKey]; },
  get isLoggedIn() { return !!mem[K.token]; },

  async set(key, value) {
    mem[key] = value;
    if (value == null) await AsyncStorage.removeItem(key);
    else await AsyncStorage.setItem(key, value);
  },
  async setToken(v) { await this.set(K.token, v); },
  async setRefresh(v) { await this.set(K.refresh, v); },
  async setSupabase(url, key) {
    await this.set(K.sbUrl, url);
    await this.set(K.sbKey, key);
  },
  async logout() {
    for (const k of Object.values(K)) { mem[k] = null; await AsyncStorage.removeItem(k); }
  },
};
