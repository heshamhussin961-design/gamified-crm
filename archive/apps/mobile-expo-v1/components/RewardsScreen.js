import { useState, useEffect, useCallback } from 'react';
import { View, Text, ScrollView, ActivityIndicator, TouchableOpacity, StyleSheet, Alert, RefreshControl } from 'react-native';
import { Api } from '../lib/api';
import { usePrefs } from '../lib/prefs';

const SUBTABS = ['leaderboard', 'badges', 'store'];

export default function RewardsScreen() {
  const { theme, t } = usePrefs();
  const s = styles(theme);
  const [sub, setSub] = useState('leaderboard');
  const [data, setData] = useState({});
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [coins, setCoins] = useState(null);

  const load = useCallback(async (which) => {
    setLoading(true);
    try {
      if (which === 'leaderboard') {
        const lb = await Api.leaderboard('weekly');
        setData((d) => ({ ...d, leaderboard: lb }));
      } else if (which === 'badges') {
        const bg = await Api.badges();
        setData((d) => ({ ...d, badges: bg }));
      } else if (which === 'store') {
        const [items, me] = await Promise.all([Api.store(), Api.me()]);
        setData((d) => ({ ...d, store: items }));
        setCoins(me.syb_coins ?? 0);
      }
    } catch { /* تجاهل */ }
    finally { setLoading(false); }
  }, []);

  useEffect(() => { load(sub); }, [sub, load]);

  async function onRefresh() { setRefreshing(true); await load(sub); setRefreshing(false); }

  async function buy(item) {
    try {
      await Api.buyItem(item.id);
      Alert.alert(t('done'), t('bought'));
      load('store');
    } catch (e) { Alert.alert(t('error'), String(e.message || e)); }
  }

  return (
    <View style={{ flex: 1 }}>
      <View style={s.subbar}>
        {SUBTABS.map((k) => (
          <TouchableOpacity key={k} style={[s.subtab, sub === k && s.subOn]} onPress={() => setSub(k)}>
            <Text style={[s.subTxt, sub === k && { color: '#0D1126', fontWeight: 'bold' }]}>{t(k)}</Text>
          </TouchableOpacity>
        ))}
      </View>

      {sub === 'store' && coins !== null && (
        <View style={s.coinsBar}><Text style={s.coinsTxt}>🪙 {coins} {t('coins')}</Text></View>
      )}

      {loading ? <Center><ActivityIndicator size="large" color={theme.gold} /></Center> : (
        <ScrollView contentContainerStyle={{ padding: 12, paddingBottom: 100 }}
          refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={theme.gold} />}>

          {sub === 'leaderboard' && (data.leaderboard || []).map((r, i) => (
            <View key={r.id || i} style={s.row}>
              <Text style={[s.rank, i < 3 && { color: theme.gold }]}>#{r.rank || i + 1}</Text>
              <Text style={s.rowName}>{r.full_name || r.name || '—'}</Text>
              <Text style={s.rowVal}>{r.total_xp ?? r.xp ?? r.score ?? 0} {t('points')}</Text>
            </View>
          ))}

          {sub === 'badges' && (
            <View style={s.badgeGrid}>
              {(data.badges || []).map((b, i) => (
                <View key={b.id || i} style={[s.badge, !b.earned && { opacity: 0.4 }]}>
                  <Text style={{ fontSize: 30 }}>{b.icon || '🏅'}</Text>
                  <Text style={s.badgeName}>{b.name || b.title || ''}</Text>
                  <Text style={s.badgeState}>{b.earned ? t('earned') : t('locked')}</Text>
                </View>
              ))}
            </View>
          )}

          {sub === 'store' && (data.store || []).map((it, i) => (
            <View key={it.id || i} style={s.storeRow}>
              <View style={{ flex: 1 }}>
                <Text style={s.rowName}>{it.name || it.title || '—'}</Text>
                {it.description ? <Text style={s.storeDesc}>{it.description}</Text> : null}
              </View>
              <TouchableOpacity style={s.buyBtn} onPress={() => buy(it)}>
                <Text style={s.buyTxt}>🪙 {it.price ?? it.cost ?? 0}</Text>
              </TouchableOpacity>
            </View>
          ))}
        </ScrollView>
      )}
    </View>
  );
}

function Center({ children }) {
  return <View style={{ flex: 1, minHeight: 240, justifyContent: 'center', alignItems: 'center' }}>{children}</View>;
}

const styles = (c) => StyleSheet.create({
  subbar: { flexDirection: 'row', gap: 8, padding: 12 },
  subtab: { flex: 1, backgroundColor: c.card, borderWidth: 1, borderColor: c.border, borderRadius: 10, paddingVertical: 8, alignItems: 'center' },
  subOn: { backgroundColor: c.gold, borderColor: c.gold },
  subTxt: { color: c.sub, fontSize: 13 },
  coinsBar: { alignItems: 'center', marginBottom: 4 },
  coinsTxt: { color: c.gold, fontWeight: 'bold', fontSize: 16 },
  row: { flexDirection: 'row', alignItems: 'center', backgroundColor: c.card, borderRadius: 10, padding: 14, marginBottom: 8 },
  rank: { color: c.sub, fontWeight: 'bold', width: 40 },
  rowName: { color: c.text, fontSize: 15, flex: 1 },
  rowVal: { color: c.gold, fontWeight: 'bold' },
  badgeGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: 10, justifyContent: 'space-between' },
  badge: { width: '31%', backgroundColor: c.card, borderRadius: 12, padding: 12, alignItems: 'center', marginBottom: 10 },
  badgeName: { color: c.text, fontSize: 12, textAlign: 'center', marginTop: 6 },
  badgeState: { color: c.muted, fontSize: 10, marginTop: 2 },
  storeRow: { flexDirection: 'row', alignItems: 'center', backgroundColor: c.card, borderRadius: 10, padding: 14, marginBottom: 8 },
  storeDesc: { color: c.muted, fontSize: 12, marginTop: 2 },
  buyBtn: { backgroundColor: c.gold, borderRadius: 8, paddingHorizontal: 14, paddingVertical: 8 },
  buyTxt: { color: '#0D1126', fontWeight: 'bold' },
});
