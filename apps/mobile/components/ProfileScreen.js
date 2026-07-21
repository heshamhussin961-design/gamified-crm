import { useState, useEffect } from 'react';
import { View, Text, ScrollView, ActivityIndicator, TouchableOpacity, StyleSheet, Alert } from 'react-native';
import { Api, COLORS } from '../lib/api';

export default function ProfileScreen() {
  const [e, setE] = useState(null);
  const [att, setAtt] = useState(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => { Api.me().then(setE).catch(() => setE({})); loadAtt(); }, []);
  async function loadAtt() { try { setAtt(await Api.attStatus()); } catch { setAtt({}); } }

  async function toggleAtt() {
    const inNow = att && (att.checked_in === true || att.is_checked_in === true);
    setBusy(true);
    try { inNow ? await Api.checkout() : await Api.checkin(); await loadAtt(); }
    catch (err) { Alert.alert('خطأ', String(err.message || err)); }
    finally { setBusy(false); }
  }

  if (e === null) return <Center><ActivityIndicator size="large" color={COLORS.gold} /></Center>;
  const inNow = att && (att.checked_in === true || att.is_checked_in === true);

  return (
    <ScrollView contentContainerStyle={{ padding: 20 }}>
      <View style={s.avatar}><Text style={s.avatarTxt}>{(e.full_name || '?').charAt(0).toUpperCase()}</Text></View>
      <Text style={s.name}>{e.full_name || '—'}</Text>
      <Text style={s.role}>{e.title || e.role || ''}</Text>

      <Stat label="المستوى" value={e.level ?? 0} />
      <Stat label="النقاط (XP)" value={e.total_xp ?? 0} />
      <Stat label="العملات" value={e.syb_coins ?? 0} />
      <Stat label="الصفقات" value={e.total_deals ?? 0} />
      <Stat label="المكالمات" value={e.total_calls ?? 0} />
      <Stat label="الرسائل" value={e.total_messages ?? 0} />

      <TouchableOpacity style={[s.attBtn, { backgroundColor: inNow ? '#d33' : '#22a745' }]} onPress={toggleAtt} disabled={busy}>
        {busy ? <ActivityIndicator color="#fff" />
          : <Text style={s.attTxt}>{inNow ? 'تسجيل خروج' : 'تسجيل حضور'}</Text>}
      </TouchableOpacity>
    </ScrollView>
  );
}

function Stat({ label, value }) {
  return (
    <View style={s.stat}>
      <Text style={{ color: '#333' }}>{label}</Text>
      <Text style={{ fontSize: 18, fontWeight: 'bold' }}>{value}</Text>
    </View>
  );
}
function Center({ children }) { return <View style={{ flex: 1, minHeight: 300, justifyContent: 'center', alignItems: 'center' }}>{children}</View>; }

const s = StyleSheet.create({
  avatar: { width: 92, height: 92, borderRadius: 46, backgroundColor: COLORS.gold, justifyContent: 'center', alignItems: 'center', alignSelf: 'center' },
  avatarTxt: { fontSize: 40, color: COLORS.navy, fontWeight: 'bold' },
  name: { fontSize: 22, fontWeight: 'bold', textAlign: 'center', marginTop: 14, color: '#111' },
  role: { color: '#888', textAlign: 'center', marginBottom: 20 },
  stat: { flexDirection: 'row', justifyContent: 'space-between', backgroundColor: '#fff', borderRadius: 10, padding: 16, marginBottom: 8, elevation: 1 },
  attBtn: { borderRadius: 12, padding: 16, alignItems: 'center', marginTop: 16 },
  attTxt: { color: '#fff', fontSize: 17, fontWeight: 'bold' },
});
