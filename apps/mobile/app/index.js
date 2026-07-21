import { useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, ActivityIndicator, StyleSheet, ScrollView } from 'react-native';
import { useRouter } from 'expo-router';
import { Session } from '../lib/session';
import { Api, COLORS } from '../lib/api';

export default function Login() {
  const router = useRouter();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  // لو داخل بالفعل، روح للرئيسية
  if (Session.isLoggedIn) {
    setTimeout(() => router.replace('/home'), 0);
  }

  async function onLogin() {
    if (!email.trim() || !password) { setError('اكتب البريد وكلمة السر'); return; }
    setLoading(true); setError(null);
    try {
      await Api.login(email.trim(), password);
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
      <Text style={s.sub}>إدارة مبيعات العقارات</Text>

      <TextInput
        style={s.input}
        placeholder="البريد الإلكتروني"
        placeholderTextColor="#ffffff55"
        keyboardType="email-address"
        autoCapitalize="none"
        value={email}
        onChangeText={(t) => { setEmail(t); setError(null); }}
      />
      <TextInput
        style={s.input}
        placeholder="كلمة السر"
        placeholderTextColor="#ffffff55"
        secureTextEntry
        value={password}
        onChangeText={(t) => { setPassword(t); setError(null); }}
      />

      {error && <Text style={s.error}>{error}</Text>}

      <TouchableOpacity style={s.btn} onPress={onLogin} disabled={loading}>
        {loading ? <ActivityIndicator color={COLORS.navy} /> : <Text style={s.btnText}>تسجيل الدخول</Text>}
      </TouchableOpacity>
    </ScrollView>
  );
}

const s = StyleSheet.create({
  wrap: { flexGrow: 1, backgroundColor: COLORS.navy, justifyContent: 'center', padding: 28 },
  title: { fontSize: 34, fontWeight: 'bold', color: '#fff', textAlign: 'center' },
  sub: { color: COLORS.gold, textAlign: 'center', marginTop: 6, marginBottom: 40 },
  input: { backgroundColor: COLORS.navy2, color: '#fff', borderRadius: 12, padding: 16, marginBottom: 16, fontSize: 16, textAlign: 'right' },
  error: { color: '#ff6b6b', textAlign: 'center', marginBottom: 12 },
  btn: { backgroundColor: COLORS.gold, borderRadius: 12, padding: 16, alignItems: 'center', marginTop: 12 },
  btnText: { color: COLORS.navy, fontSize: 17, fontWeight: 'bold' },
});
