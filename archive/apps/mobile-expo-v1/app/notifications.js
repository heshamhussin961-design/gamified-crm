import { useState, useEffect, useCallback } from 'react';
import { View, Text, FlatList, ActivityIndicator, RefreshControl, StyleSheet } from 'react-native';
import { Api } from '../lib/api';
import { usePrefs } from '../lib/prefs';
import { fmtDate } from '../components/LeadsScreen';

export default function Notifications() {
  const { theme, t } = usePrefs();
  const s = styles(theme);
  const [items, setItems] = useState(null);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    try { setItems(await Api.notifications()); } catch { setItems([]); }
  }, []);
  useEffect(() => { load(); }, [load]);
  async function onRefresh() { setRefreshing(true); await load(); setRefreshing(false); }

  if (items === null) return <View style={s.center}><ActivityIndicator size="large" color={theme.gold} /></View>;

  return (
    <FlatList
      data={items}
      keyExtractor={(it, i) => String(it.id || i)}
      contentContainerStyle={{ padding: 12 }}
      refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} />}
      ListEmptyComponent={<View style={s.center}><Text style={{ color: theme.sub }}>{t('noNotifications')}</Text></View>}
      renderItem={({ item }) => (
        <View style={s.card}>
          <View style={s.dot}><Text>🔔</Text></View>
          <View style={{ flex: 1 }}>
            <Text style={s.title}>{item.title || item.message || t('notif')}</Text>
            {item.body ? <Text style={s.body}>{item.body}</Text> : null}
            {item.created_at ? <Text style={s.date}>{fmtDate(item.created_at)}</Text> : null}
          </View>
        </View>
      )}
    />
  );
}

const styles = (c) => StyleSheet.create({
  center: { flex: 1, minHeight: 300, justifyContent: 'center', alignItems: 'center' },
  card: { flexDirection: 'row', backgroundColor: c.card, borderRadius: 10, padding: 14, marginBottom: 8, elevation: 1 },
  dot: { width: 40, height: 40, borderRadius: 20, backgroundColor: c.gold, justifyContent: 'center', alignItems: 'center', marginLeft: 12 },
  title: { fontWeight: 'bold', color: c.text },
  body: { color: c.sub, marginTop: 2 },
  date: { color: c.muted, fontSize: 12, marginTop: 4 },
});
