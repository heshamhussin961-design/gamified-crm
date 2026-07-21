import { useState, useEffect, useCallback } from 'react';
import { View, Text, TouchableOpacity, ActivityIndicator, ScrollView, RefreshControl, StyleSheet, Alert } from 'react-native';
import { Api } from '../lib/api';
import { usePrefs } from '../lib/prefs';

export default function PartnershipsScreen() {
  const { theme, t } = usePrefs();
  const s = styles(theme);
  const [my, setMy] = useState(null);
  const [busy, setBusy] = useState(false);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    try { setMy(await Api.ptMy()); } catch { setMy({}); }
  }, []);
  useEffect(() => { load(); }, [load]);
  async function onRefresh() { setRefreshing(true); await load(); setRefreshing(false); }

  async function act(fn, okMsg) {
    setBusy(true);
    try { await fn(); Alert.alert('تم', okMsg); await load(); }
    catch (e) { Alert.alert('خطأ', String(e.message || e)); }
    finally { setBusy(false); }
  }

  if (my === null) return <Center><ActivityIndicator size="large" color={theme.gold} /></Center>;

  const invites = my.pending_invites || my.invites || [];
  const active = my.active || my.partnerships || [];

  return (
    <ScrollView contentContainerStyle={{ padding: 12 }}
      refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} />}>
      <Text style={s.section}>دعوات واردة</Text>
      {invites.length === 0 ? <Muted>لا توجد دعوات</Muted> : invites.map((inv, i) => (
        <View key={i} style={s.card}>
          <View style={{ flex: 1 }}>
            <Text style={s.name}>{inv.requester_name || inv.partner_name || 'دعوة شراكة'}</Text>
            <Text style={s.muted}>حصتك: {inv.partner_share ?? '-'}%</Text>
          </View>
          <TouchableOpacity disabled={busy} onPress={() => act(() => Api.ptAccept(String(inv.id)), 'الشراكة بقت نشطة 🎉')}>
            <Text style={{ color: '#22a745', fontWeight: 'bold', marginLeft: 14 }}>قبول</Text>
          </TouchableOpacity>
          <TouchableOpacity disabled={busy} onPress={() => act(() => Api.ptReject(String(inv.id)), 'تم الرفض')}>
            <Text style={{ color: '#e5484d' }}>رفض</Text>
          </TouchableOpacity>
        </View>
      ))}

      <Text style={s.section}>شراكات نشطة</Text>
      {active.length === 0 ? <Muted>لا توجد شراكات نشطة</Muted> : active.map((p, i) => (
        <View key={i} style={s.card}>
          <View style={{ flex: 1 }}>
            <Text style={s.name}>🤝 {p.partner_name || p.requester_name || 'شريك'}</Text>
            <Text style={s.muted}>حصتك: {p.my_share ?? p.requester_share ?? '-'}%</Text>
          </View>
          <TouchableOpacity disabled={busy} onPress={() => act(() => Api.ptEnd(String(p.id)), 'تم فسخ الشراكة')}>
            <Text style={{ color: '#e5484d' }}>فسخ</Text>
          </TouchableOpacity>
        </View>
      ))}
    </ScrollView>
  );
}

function Center({ children }) { return <View style={{ flex: 1, minHeight: 300, justifyContent: 'center', alignItems: 'center' }}>{children}</View>; }
function Muted({ children }) {
  const { theme } = usePrefs();
  return <Text style={{ color: theme.muted, padding: 8 }}>{children}</Text>;
}

const styles = (c) => StyleSheet.create({
  section: { fontWeight: 'bold', fontSize: 16, color: '#B8860B', marginTop: 12, marginBottom: 8 },
  card: { flexDirection: 'row', alignItems: 'center', backgroundColor: c.card, borderRadius: 12, padding: 14, marginBottom: 8, elevation: 1 },
  name: { fontWeight: 'bold', color: c.text },
  muted: { color: c.sub, fontSize: 13 },
});
