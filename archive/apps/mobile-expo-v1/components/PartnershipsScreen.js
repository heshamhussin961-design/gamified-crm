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
    try { await fn(); Alert.alert(t('done'), okMsg); await load(); }
    catch (e) { Alert.alert(t('error'), String(e.message || e)); }
    finally { setBusy(false); }
  }

  if (my === null) return <Center><ActivityIndicator size="large" color={theme.gold} /></Center>;

  const invites = my.pending_invites || my.invites || [];
  const active = my.active || my.partnerships || [];

  return (
    <ScrollView contentContainerStyle={{ padding: 12 }}
      refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} />}>
      <Text style={s.section}>{t('incomingInvites')}</Text>
      {invites.length === 0 ? <Muted>{t('noInvites')}</Muted> : invites.map((inv, i) => (
        <View key={i} style={s.card}>
          <View style={{ flex: 1 }}>
            <Text style={s.name}>{inv.requester_name || inv.partner_name || t('partnershipInvite')}</Text>
            <Text style={s.muted}>{t('yourShare')}: {inv.partner_share ?? '-'}%</Text>
          </View>
          <TouchableOpacity disabled={busy} onPress={() => act(() => Api.ptAccept(String(inv.id)), t('partnerActive'))}>
            <Text style={{ color: '#22a745', fontWeight: 'bold', marginLeft: 14 }}>{t('accept')}</Text>
          </TouchableOpacity>
          <TouchableOpacity disabled={busy} onPress={() => act(() => Api.ptReject(String(inv.id)), t('rejected'))}>
            <Text style={{ color: '#e5484d' }}>{t('reject')}</Text>
          </TouchableOpacity>
        </View>
      ))}

      <Text style={s.section}>{t('activePartners')}</Text>
      {active.length === 0 ? <Muted>{t('noActive')}</Muted> : active.map((p, i) => (
        <View key={i} style={s.card}>
          <View style={{ flex: 1 }}>
            <Text style={s.name}>🤝 {p.partner_name || p.requester_name || t('partner')}</Text>
            <Text style={s.muted}>{t('yourShare')}: {p.my_share ?? p.requester_share ?? '-'}%</Text>
          </View>
          <TouchableOpacity disabled={busy} onPress={() => act(() => Api.ptEnd(String(p.id)), t('ended'))}>
            <Text style={{ color: '#e5484d' }}>{t('endP')}</Text>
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
  section: { fontWeight: 'bold', fontSize: 16, color: c.gold, marginTop: 12, marginBottom: 8 },
  card: { flexDirection: 'row', alignItems: 'center', backgroundColor: c.card, borderRadius: 12, padding: 14, marginBottom: 8, elevation: 1 },
  name: { fontWeight: 'bold', color: c.text },
  muted: { color: c.sub, fontSize: 13 },
});
