import { useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, ActivityIndicator, ScrollView, StyleSheet } from 'react-native';
import { useRouter } from 'expo-router';
import { Api, COLORS } from '../lib/api';

export default function AddLead() {
  const router = useRouter();
  const [name, setName] = useState('');
  const [phone, setPhone] = useState('');
  const [email, setEmail] = useState('');
  const [notes, setNotes] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);

  async function save() {
    if (!name.trim() || !phone.trim()) { setError('الاسم ورقم الهاتف مطلوبان'); return; }
    setSaving(true); setError(null);
    try {
      await Api.createLead(name.trim(), phone.trim(), email.trim(), notes.trim());
      router.back();
    } catch (e) {
      setError(String(e.message || e));
    } finally {
      setSaving(false);
    }
  }

  return (
    <ScrollView contentContainerStyle={{ padding: 16 }}>
      <Field label="الاسم *" value={name} onChangeText={setName} />
      <Field label="رقم الهاتف *" value={phone} onChangeText={setPhone} keyboardType="phone-pad" />
      <Field label="البريد الإلكتروني" value={email} onChangeText={setEmail} keyboardType="email-address" />
      <Field label="ملاحظات" value={notes} onChangeText={setNotes} multiline />
      {error && <Text style={{ color: 'red', marginBottom: 12 }}>{error}</Text>}
      <TouchableOpacity style={s.btn} onPress={save} disabled={saving}>
        {saving ? <ActivityIndicator color={COLORS.navy} /> : <Text style={s.btnTxt}>حفظ</Text>}
      </TouchableOpacity>
    </ScrollView>
  );
}

function Field({ label, ...props }) {
  return (
    <View style={{ marginBottom: 14 }}>
      <Text style={{ marginBottom: 6, color: '#333' }}>{label}</Text>
      <TextInput style={s.input} {...props} />
    </View>
  );
}

const s = StyleSheet.create({
  input: { backgroundColor: '#fff', borderWidth: 1, borderColor: '#ddd', borderRadius: 8, padding: 12, fontSize: 15, textAlign: 'right' },
  btn: { backgroundColor: COLORS.gold, borderRadius: 10, padding: 16, alignItems: 'center', marginTop: 10 },
  btnTxt: { color: COLORS.navy, fontSize: 17, fontWeight: 'bold' },
});
