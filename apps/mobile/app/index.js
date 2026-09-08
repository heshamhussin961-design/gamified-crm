import { useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, ActivityIndicator, StyleSheet, ScrollView } from 'react-native';
import { useRouter } from 'expo-router';
import { Session } from '../lib/session';
import { Api } from '../lib/api';
import { usePrefs } from '../lib/prefs';

export default function Login() {
  const { theme, t } = usePrefs();
  const s = styles(theme);
  const router = useRouter();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  // ⚠️ الدخول بقى خطوتين لو الحساب مفعّل عليه 2FA: كلمة السر بتدّي
  // توكن ناقص (`aal1`)، والسيرفر بيرفضه لحد ما الكود يتأكد.
  const [needCode, setNeedCode] = useState(false);
  const [code, setCode] = useState('');

  // لو داخل بالفعل، روح للرئيسية
  if (Session.isLoggedIn) {
    setTimeout(() => router.replace('/home'), 0);
  }

  async function onLogin() {
    if (!email.trim() || !password) { setError('اكتب البريد وكلمة السر'); return; }
    setLoading(true); setError(null);
    try {
      await Api.login(email.trim(), password);
      // الحساب مفعّل عليه تحقق بخطوتين؟ نطلب الكود قبل ما ندخل،
      // بدل ما الشاشة الجاية تاخد 401 وتبان كإنها عطل.
      if (await Api.mfaNeeded()) {
        setNeedCode(true);
        return;
      }
      router.replace('/home');
    } catch (e) {
      setError(String(e.message || e));
    } finally {
      setLoading(false);
    }
  }

  async function onVerify() {
    const c = String(code || '').replace(/\D/g, '');
    if (c.length !== 6) { setError('الكود ٦ أرقام'); return; }
    setLoading(true); setError(null);
    try {
      await Api.mfaChallengeVerify(c);
      router.replace('/home');
    } catch (e) {
      setError(String(e.message || e));
    } finally {
      setLoading(false);
    }
  }

  return (
    <ScrollView contentContainerStyle={s.wrap}>
      <Text style={s.title}>AlSaeb CRM</Text>
      <Text style={s.sub}>{t('appSubtitle')}</Text>

      {needCode ? (
        <>
          <Text style={[s.sub, { marginBottom: 8 }]}>🔐 اكتب الكود من تطبيق المصادقة</Text>
          <TextInput
            style={[s.input, { letterSpacing: 6, textAlign: 'center' }]}
            placeholder="000000"
            placeholderTextColor="#ffffff55"
            keyboardType="number-pad"
            maxLength={6}
            value={code}
            onChangeText={(v) => { setCode(v); setError(null); }}
          />
          {error && <Text style={s.error}>{error}</Text>}
          <TouchableOpacity style={s.btn} onPress={onVerify} disabled={loading}>
            {loading ? <ActivityIndicator color={theme.navy} /> : <Text style={s.btnText}>دخول</Text>}
          </TouchableOpacity>
        </>
      ) : (
      <>
      <TextInput
        style={s.input}
        placeholder={t('emailPh')}
        placeholderTextColor="#ffffff55"
        keyboardType="email-address"
        autoCapitalize="none"
        value={email}
        onChangeText={(t) => { setEmail(t); setError(null); }}
      />
      <TextInput
        style={s.input}
        placeholder={t('passwordPh')}
        placeholderTextColor="#ffffff55"
        secureTextEntry
        value={password}
        onChangeText={(t) => { setPassword(t); setError(null); }}
      />

      {error && <Text style={s.error}>{error}</Text>}

      <TouchableOpacity style={s.btn} onPress={onLogin} disabled={loading}>
        {loading ? <ActivityIndicator color={theme.navy} /> : <Text style={s.btnText}>{t('login')}</Text>}
      </TouchableOpacity>
      </>
      )}
    </ScrollView>
  );
}

const styles = (c) => StyleSheet.create({
  wrap: { flexGrow: 1, backgroundColor: c.navy, justifyContent: 'center', padding: 28 },
  title: { fontSize: 34, fontWeight: 'bold', color: '#fff', textAlign: 'center' },
  sub: { color: c.gold, textAlign: 'center', marginTop: 6, marginBottom: 40 },
  input: { backgroundColor: c.navy2, color: '#fff', borderRadius: 12, padding: 16, marginBottom: 16, fontSize: 16, textAlign: 'right' },
  error: { color: '#ff6b6b', textAlign: 'center', marginBottom: 12 },
  btn: { backgroundColor: c.gold, borderRadius: 12, padding: 16, alignItems: 'center', marginTop: 12 },
  btnText: { color: c.navy, fontSize: 17, fontWeight: 'bold' },
});
