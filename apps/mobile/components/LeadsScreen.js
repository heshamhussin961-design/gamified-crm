import { useState, useEffect, useCallback } from 'react';
import { View, Text, FlatList, TouchableOpacity, ActivityIndicator, RefreshControl, StyleSheet } from 'react-native';
import { useRouter } from 'expo-router';
import { Api, COLORS } from '../lib/api';

export function fmtDate(iso) {
  if (!iso) return '';
  try {
    const d = new Date(iso);
    const p = (n) => String(n).padStart(2, '0');
    return `${p(d.getDate())}-${p(d.getMonth() + 1)}-${d.getFullYear()}  ${p(d.getHours())}:${p(d.getMinutes())}`;
  } catch { return String(iso).slice(0, 10); }
}

export default function LeadsScreen({ reloadSignal }) {
  const router = useRouter();
  const [leads, setLeads] = useState(null);
  const [error, setError] = useState(null);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    try { setLeads(await Api.leads()); setError(null); }
    catch (e) { setError(String(e.message || e)); setLeads([]); }
  }, []);

  useEffect(() => { load(); }, [load, reloadSignal]);

  async function onRefresh() { setRefreshing(true); await load(); setRefreshing(false); }

  if (leads === null) return <Center><ActivityIndicator size="large" color={COLORS.gold} /></Center>;
  if (error) return <Center><Text style={{ color: 'red' }}>{error}</Text></Center>;

  return (
    <FlatList
      data={leads}
      keyExtractor={(item, i) => String(item.id || i)}
      contentContainerStyle={{ padding: 12 }}
      refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} />}
      ListEmptyComponent={<Center><Text>لا يوجد عملاء بعد</Text></Center>}
      renderItem={({ item }) => (
        <TouchableOpacity style={s.card} onPress={() => router.push({
          pathname: `/lead/${item.id}`,
          params: { name: item.name || '', phone: item.phone || '', status: item.status || 'new', source: item.source || '' },
        })}>
          <View style={s.avatar}><Text style={s.avatarTxt}>{(item.name || '?').charAt(0).toUpperCase()}</Text></View>
          <View style={{ flex: 1 }}>
            <Text style={s.name}>{item.name || '—'}</Text>
            <Text style={s.phone}>{item.phone || ''}</Text>
            {item.created_at ? <Text style={s.date}>أُضيف: {fmtDate(item.created_at)}</Text> : null}
          </View>
          <View style={s.chip}><Text style={s.chipTxt}>{item.status || 'new'}</Text></View>
        </TouchableOpacity>
      )}
    />
  );
}

function Center({ children }) {
  return <View style={{ flex: 1, minHeight: 300, justifyContent: 'center', alignItems: 'center' }}>{children}</View>;
}

const s = StyleSheet.create({
  card: { flexDirection: 'row', alignItems: 'center', backgroundColor: '#fff', borderRadius: 12, padding: 12, marginBottom: 8, elevation: 1 },
  avatar: { width: 44, height: 44, borderRadius: 22, backgroundColor: COLORS.gold, justifyContent: 'center', alignItems: 'center', marginLeft: 12 },
  avatarTxt: { color: COLORS.navy, fontWeight: 'bold', fontSize: 18 },
  name: { fontWeight: 'bold', fontSize: 15, color: '#111' },
  phone: { color: '#666' },
  date: { color: '#999', fontSize: 12 },
  chip: { backgroundColor: '#eee', borderRadius: 12, paddingHorizontal: 10, paddingVertical: 4 },
  chipTxt: { fontSize: 11, color: '#333' },
});
