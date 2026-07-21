import { createContext, useContext, useEffect, useState } from 'react';
import { I18nManager } from 'react-native';
import * as SecureStore from 'expo-secure-store';

// ─────────── الألوان ───────────
const LIGHT = {
  dark: false,
  navy: '#0D1126', navy2: '#1C254A', gold: '#D4AF37',
  bg: '#F5F6FA', card: '#FFFFFF',
  text: '#111111', sub: '#666666', muted: '#999999',
  chip: '#EEEEEE', chipTxt: '#333333',
  border: '#EEEEEE', tabbar: '#FFFFFF',
  headerBg: '#0D1126', headerTxt: '#FFFFFF',
};

const DARK = {
  dark: true,
  navy: '#0B0E1F', navy2: '#161C38', gold: '#D4AF37',
  bg: '#0F1320', card: '#1A1F33',
  text: '#F2F4F8', sub: '#A9B0C4', muted: '#7C8499',
  chip: '#252B45', chipTxt: '#D6DBEA',
  border: '#252B45', tabbar: '#151A2C',
  headerBg: '#0B0E1F', headerTxt: '#F2F4F8',
};

// ─────────── الترجمة ───────────
const STRINGS = {
  ar: {
    leads: 'العملاء', projects: 'المشاريع', tasks: 'المهام',
    partners: 'الشراكات', profile: 'حسابي',
    newLead: '＋ عميل جديد', leadDetails: 'تفاصيل العميل',
    addLead: 'عميل جديد', notifications: 'الإشعارات',
    noLeads: 'لا يوجد عملاء بعد', added: 'أُضيف',
    level: 'المستوى', xp: 'النقاط (XP)', coins: 'العملات',
    deals: 'الصفقات', calls: 'المكالمات', messages: 'الرسائل',
    checkIn: 'تسجيل حضور', checkOut: 'تسجيل خروج',
    settings: 'الإعدادات', language: 'اللغة', darkMode: 'الوضع الليلي',
    on: 'مفعّل', off: 'مطفي', error: 'خطأ',
    restartNote: 'اقفل التطبيق وافتحه تاني عشان يتظبط اتجاه الشاشة',
    total: 'الإجمالي',
    changePhoto: 'تغيير الصورة',
    changePassword: 'تغيير كلمة السر',
    newPassword: 'كلمة السر الجديدة',
    confirmPassword: 'تأكيد كلمة السر',
    save: 'حفظ',
    cancel: 'إلغاء',
    done: 'تم',
    photoUpdated: 'اتغيرت الصورة',
    passwordUpdated: 'اتغيرت كلمة السر',
    passwordShort: 'كلمة السر لازم 8 حروف على الأقل',
    passwordMismatch: 'كلمتا السر مش متطابقتين',
    permissionNeeded: 'محتاج إذن الوصول للصور',
    checkedInAlready: 'إنت مسجّل حضور بالفعل',
    editLead: 'تعديل بيانات العميل',
    fName: 'الاسم', fPhone: 'التليفون', fEmail: 'الإيميل',
    fBudget: 'الميزانية', fLocation: 'المنطقة المفضلة', fType: 'نوع العقار',
    leadUpdated: 'اتحدّثت البيانات',
    transfer: 'تحويل لزميل', transferred: 'اتحوّل الليد',
    pickColleague: 'اختار الزميل',
    locationNeeded: 'محتاج إذن الموقع عشان تسجّل حضور',
    locating: 'بيحدد موقعك...',
    late: 'متأخر', onTime: 'في الميعاد',
    search: 'دوّر باسم أو رقم...', all: 'الكل',
    loadMore: 'حمّل المزيد', loading: 'بيحمّل...',
    noResults: 'مفيش نتايج',
    meeting: 'اجتماع', meetingLogged: 'اتسجّل الاجتماع',
    attHistory: 'سجل الحضور', hours: 'ساعات', noHistory: 'مفيش سجل',
    rewards: 'التحفيز', leaderboard: 'لوحة الشرف', badges: 'الشارات',
    store: 'المتجر', quests: 'المهام اليومية', buy: 'شراء', bought: 'اتشرى ✅',
    rank: 'الترتيب', points: 'نقطة', locked: 'مقفول', earned: 'محصّل',
    weekly: 'أسبوعي', monthly: 'شهري', allTime: 'الكل',
    notEnough: 'رصيدك مش كفاية',
  },
  en: {
    leads: 'Leads', projects: 'Projects', tasks: 'Tasks',
    partners: 'Partners', profile: 'Profile',
    newLead: '＋ New Lead', leadDetails: 'Lead Details',
    addLead: 'New Lead', notifications: 'Notifications',
    noLeads: 'No leads yet', added: 'Added',
    level: 'Level', xp: 'Points (XP)', coins: 'Coins',
    deals: 'Deals', calls: 'Calls', messages: 'Messages',
    checkIn: 'Check In', checkOut: 'Check Out',
    settings: 'Settings', language: 'Language', darkMode: 'Dark Mode',
    on: 'On', off: 'Off', error: 'Error',
    restartNote: 'Close and reopen the app to apply layout direction',
    total: 'Total',
    changePhoto: 'Change Photo',
    changePassword: 'Change Password',
    newPassword: 'New Password',
    confirmPassword: 'Confirm Password',
    save: 'Save',
    cancel: 'Cancel',
    done: 'Done',
    photoUpdated: 'Photo updated',
    passwordUpdated: 'Password updated',
    passwordShort: 'Password must be at least 8 characters',
    passwordMismatch: 'Passwords do not match',
    permissionNeeded: 'Photo library permission needed',
    checkedInAlready: 'You are already checked in',
    editLead: 'Edit Lead',
    fName: 'Name', fPhone: 'Phone', fEmail: 'Email',
    fBudget: 'Budget', fLocation: 'Preferred Area', fType: 'Property Type',
    leadUpdated: 'Lead updated',
    transfer: 'Transfer', transferred: 'Lead transferred',
    pickColleague: 'Pick a colleague',
    locationNeeded: 'Location permission is required to check in',
    locating: 'Getting your location...',
    late: 'Late', onTime: 'On time',
    search: 'Search name or phone...', all: 'All',
    loadMore: 'Load more', loading: 'Loading...',
    noResults: 'No results',
    meeting: 'Meeting', meetingLogged: 'Meeting logged',
    attHistory: 'Attendance History', hours: 'hrs', noHistory: 'No records',
    rewards: 'Rewards', leaderboard: 'Leaderboard', badges: 'Badges',
    store: 'Store', quests: 'Daily Quests', buy: 'Buy', bought: 'Purchased',
    rank: 'Rank', points: 'pts', locked: 'Locked', earned: 'Earned',
    weekly: 'Weekly', monthly: 'Monthly', allTime: 'All-time',
    notEnough: 'Not enough coins',
  },
};

const KEY_THEME = 'pref_theme';
const KEY_LANG = 'pref_lang';

const Ctx = createContext(null);

export function PrefsProvider({ children }) {
  const [dark, setDark] = useState(true);   // الوضع الليلي افتراضي
  const [lang, setLangState] = useState('ar');
  const [ready, setReady] = useState(false);

  useEffect(() => {
    (async () => {
      try {
        const t = await SecureStore.getItemAsync(KEY_THEME);
        const l = await SecureStore.getItemAsync(KEY_LANG);
        if (t) setDark(t === 'dark');
        if (l) setLangState(l);
      } catch {}
      setReady(true);
    })();
  }, []);

  async function toggleTheme() {
    const next = !dark;
    setDark(next);
    try { await SecureStore.setItemAsync(KEY_THEME, next ? 'dark' : 'light'); } catch {}
  }

  async function setLang(next) {
    setLangState(next);
    try { await SecureStore.setItemAsync(KEY_LANG, next); } catch {}
    try {
      const rtl = next === 'ar';
      I18nManager.allowRTL(rtl);
      I18nManager.forceRTL(rtl);
    } catch {}
  }

  const theme = dark ? DARK : LIGHT;
  const t = (k) => (STRINGS[lang] && STRINGS[lang][k]) || STRINGS.ar[k] || k;

  return (
    <Ctx.Provider value={{ theme, dark, toggleTheme, lang, setLang, t, ready }}>
      {children}
    </Ctx.Provider>
  );
}

export function usePrefs() {
  const v = useContext(Ctx);
  if (!v) throw new Error('usePrefs لازم يكون جوه PrefsProvider');
  return v;
}
