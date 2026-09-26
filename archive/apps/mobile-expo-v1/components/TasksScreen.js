import { useState, useEffect, useCallback } from 'react';
import { View, Text, FlatList, TouchableOpacity, ActivityIndicator, RefreshControl, StyleSheet, Alert } from 'react-native';
import { Api } from '../lib/api';
import { usePrefs } from '../lib/prefs';

export default function TasksScreen() {
  const { theme, t } = usePrefs();
  const s = styles(theme);
  const [items, setItems] = useState(null);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    try { setItems(await Api.quests()); } catch { setItems([]); }
  }, []);
  useEffect(() => { load(); }, [load]);
  async function onRefresh() { setRefreshing(true); await load(); setRefreshing(false); }

  async function complete(id) {
    try { await Api.completeQuest(id); load(); }
    catch (e) { Alert.alert(t('error'), String(e.message || e)); }
  }

  if (items === null) return <Center><ActivityIndicator size="large" color={theme.gold} /></Center>;

  return (
    <FlatList
      data={items}
      keyExtractor={(it, i) => String(it.id || i)}
      contentContainerStyle={{ padding: 12 }}
      refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} />}
      ListEmptyComponent={<Center><Text style={{ color: theme.sub }}>{t('noTasks')}</Text></Center>}
      renderItem={({ item }) => {
        const done = item.completed === true || item.status === 'completed';
        return (
          <View style={s.card}>
            <Text style={{ fontSize: 20, marginLeft: 10 }}>{done ? '✅' : '🚩'}</Text>
            <View style={{ flex: 1 }}>
              <Text style={s.title}>{item.title || item.name || t('taskFallback')}</Text>
              {item.description ? <Text style={s.desc}>{item.description}</Text> : null}
            </View>
            {done ? <Text style={{ color: '#22a745' }}>{t('taskDone')}</Text>
              : <TouchableOpacity onPress={() => complete(String(item.id))}><Text style={{ color: theme.gold, fontWeight: 'bold' }}>{t('finish')}</Text></TouchableOpacity>}
          </View>
        );
      }}
    />
  );
}

function Center({ children }) {
  return <View style={{ flex: 1, minHeight: 300, justifyContent: 'center', alignItems: 'center' }}>{children}</View>;
}

const styles = (c) => StyleSheet.create({
  card: { flexDirection: 'row', alignItems: 'center', backgroundColor: c.card, borderRadius: 12, padding: 14, marginBottom: 8, elevation: 1 },
  title: { fontWeight: 'bold', color: c.text },
  desc: { color: c.sub, fontSize: 13 },
});
