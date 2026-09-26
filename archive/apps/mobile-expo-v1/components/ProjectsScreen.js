import { useState, useEffect, useCallback } from 'react';
import { View, Text, Image, FlatList, ActivityIndicator, RefreshControl, StyleSheet } from 'react-native';
import { Api } from '../lib/api';
import { usePrefs } from '../lib/prefs';

export default function ProjectsScreen() {
  const { theme, t } = usePrefs();
  const s = styles(theme);
  const [items, setItems] = useState(null);
  const [error, setError] = useState(null);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    try { setItems(await Api.offplan()); setError(null); }
    catch (e) { setError(String(e.message || e)); setItems([]); }
  }, []);
  useEffect(() => { load(); }, [load]);
  async function onRefresh() { setRefreshing(true); await load(); setRefreshing(false); }

  if (items === null) return <Center><ActivityIndicator size="large" color={theme.gold} /></Center>;
  if (error) return <Center><Text style={{ color: '#e5484d' }}>{error}</Text></Center>;

  return (
    <FlatList
      data={items}
      keyExtractor={(it, i) => String(it.id || i)}
      contentContainerStyle={{ padding: 12 }}
      refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} />}
      ListEmptyComponent={<Center><Text style={{ color: theme.sub }}>{t('noProjects')}</Text></Center>}
      renderItem={({ item }) => {
        const imgs = Array.isArray(item.images) ? item.images : [];
        const img = imgs.length ? String(imgs[0]) : null;
        const plan = Array.isArray(item.payment_plan) && item.payment_plan.length
          ? (item.payment_plan[0].plan || '') : '';
        return (
          <View style={s.card}>
            {img ? <Image source={{ uri: img }} style={s.img} /> : null}
            <View style={{ padding: 12 }}>
              <Text style={s.name}>{item.name || '—'}</Text>
              {item.developer ? <Text style={s.muted}>{item.developer}</Text> : null}
              {item.location ? <Text style={s.mutedSm}>{item.location}</Text> : null}
              <View style={s.row}>
                {item.price_from ? <Text style={s.price}>{t('priceFrom')} {item.price_from} {t('currency')}</Text> : null}
                {plan ? <View style={s.chip}><Text style={s.chipTxt}>{t('plan')}: {plan}</Text></View> : null}
              </View>
            </View>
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
  card: { backgroundColor: c.card, borderRadius: 12, marginBottom: 12, overflow: 'hidden', elevation: 1 },
  img: { width: '100%', height: 170 },
  name: { fontWeight: 'bold', fontSize: 16, color: c.text },
  muted: { color: c.sub, marginTop: 2 },
  mutedSm: { color: c.muted, fontSize: 13 },
  row: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginTop: 8 },
  price: { color: '#B8860B', fontWeight: 'bold' },
  chip: { backgroundColor: c.chip, borderRadius: 12, paddingHorizontal: 10, paddingVertical: 4 },
  chipTxt: { fontSize: 11, color: c.chipTxt },
});
