import AsyncStorage from '@react-native-async-storage/async-storage';

// تخزين التوكن وبيانات Supabase — نفس فكرة Session في التطبيق الأصلي
const K = {
  token: 'token',
  refresh: 'refresh',
  sbUrl: 'sb_url',
  sbKey: 'sb_key',
  // رقم الجهاز — بيتولّد مرة واحدة ويعيش مع التطبيق.
  // السيرفر بيحسب حدود المعدّل **لكل جهاز**، فمن غيره كل أجهزة
  // الموظف بتتحسب جهاز واحد وبتاكل حصة بعض. وبيظهر كمان في
  // account_devices فالأدمن يشوف الموظف فاتح من فين.
  device: 'device_id',
};

// كاش في الذاكرة عشان القراءة تبقى فورية
const mem = {};

export const Session = {
  async init() {
    for (const k of Object.values(K)) {
      mem[k] = await AsyncStorage.getItem(k);
    }
    // أول تشغيل → نولّد رقم الجهاز ونحفظه. حروف وأرقام بس عشان
    // السيرفر بينضّف أي حاجة تانية بره النمط ده.
    if (!mem[K.device]) {
      const id = 'm' + Date.now().toString(36) + Math.random().toString(36).slice(2, 10);
      await this.set(K.device, id);
    }
  },
  get token() { return mem[K.token]; },
  get refreshToken() { return mem[K.refresh]; },
  get supabaseUrl() { return mem[K.sbUrl]; },
  get supabaseKey() { return mem[K.sbKey]; },
  get isLoggedIn() { return !!mem[K.token]; },
  get deviceId() { return mem[K.device]; },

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
    // ⚠️ رقم الجهاز **مابيتمسحش** مع تسجيل الخروج. الجهاز هو نفسه
    // الجهاز بعد ما المندوب يدخل تاني — ومسحه معناه صف جديد في
    // account_devices كل مرة، والحد (٤) يتاكل من نفس التليفون.
    for (const k of Object.values(K)) {
      if (k === K.device) continue;
      mem[k] = null; await AsyncStorage.removeItem(k);
    }
  },
};
