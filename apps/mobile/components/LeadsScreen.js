import { useState, useEffect, useCallback, useRef } from 'react';
import {
  View, Text, FlatList, TouchableOpacity, ActivityIndicator,
  RefreshControl, StyleSheet, TextInput, ScrollView,
} from 'react-native';
import { useRouter } from 'expo-router';
import { Api, LEAD_STATUS_KEYS, onLeadChange } from '../lib/api';
import { usePrefs } from '../lib/prefs';

export function fmtDate(iso) {
  if (!iso) return '';
  try {
    const d = new Date(iso);
    const p = (n) => String(n).padStart(2, '0');
    return `${p(d.getDate())}-${p(d.getMonth() + 1)}-${d.getFullYear()}  ${p(d.getHours())}:${p(d.getMinutes())}`;
  } catch { return String(iso).slice(0, 10); }
}

const PER_PAGE = 30;

export default function LeadsScreen({ reloadSignal }) {
  const router = useRouter();
  const { theme, t } = usePrefs();

  const [leads, setLeads] = useState(null);
  const [total, setTotal] = useState(null);
  const [hasMore, setHasMore] = useState(false);
  const [page, setPage] = useState(1);
  const [error, setError] = useState(null);
  const [refreshing, setRefreshing] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);

  const [query, setQuery] = useState('');
  const [status, setStatus] = useState('');
  const debounce = useRef(null);

  const fetchPage = useCallback(async (p, { append = false } = {}) => {
    try {
      const r = await Api.leads({ page: p, perPage: PER_PAGE, search: query.trim(), status });
      setError(null);
      setTotal(r.total);
      setHasMore(r.hasMore);
      setLeads((prev) => (append && prev ? [...prev, ...r.leads] : r.leads));
    } catch (e) {
      setError(String(e.message || e));
      if (!append) setLeads([]);
    }
  }, [query, status]);

  // أول تحميل + إعادة التحميل عند تغيير البحث/الفلتر (بتأخير عشان ما نضربش السيرفر كل حرف)
  useEffect(() => {
    if (debounce.current) clearTimeout(debounce.current);
    debounce.current = setTimeout(() => {
      setPage(1);
      setLeads(null);
      fetchPage(1);
    }, query ? 400 : 0);
    return () => debounce.current && clearTimeout(debounce.current);
  }, [fetchPage, reloadSignal]);

  // تغيير الحالة من شاشة الليد يظهر هنا فورًا من غير ريفرش.
  useEffect(() => onLeadChange(({ id, status: st }) => {
    setLeads((prev) => prev && prev.map((l) => (String(l.id) === String(id) ? { ...l, status: st } : l)));
  }), []);

  async function onRefresh() {
    setRefreshing(true);
    setPage(1);
    await fetchPage(1);
    setRefreshing(false);
  }

  async function loadMore() {
    if (loadingMore || !hasMore) return;
    setLoadingMore(true);
    const next = page + 1;
    await fetchPage(next, { append: true });
    setPage(next);
    setLoadingMore(false);
  }

  const s = styles(theme);
  const filters = [['', t('all')], ...LEAD_STATUS_KEYS.map((k) => [k, t('st_' + k)])];

  return (
    <View style={{ flex: 1 }}>
      <View style={s.searchWrap}>
        <TextInput
          style={s.search}
          placeholder={t('search')}
          placeholderTextColor={theme.muted}
          value={query}
          onChangeText={setQuery}
          returnKeyType="search"
        />
        {query ? (
          <TouchableOpacity onPress={() => setQuery('')} style={s.clear}>
            <Text style={{ color: theme.muted, fontSize: 16 }}>✕</Text>
          </TouchableOpacity>
        ) : null}
      </View>

      <ScrollView horizontal showsHorizontalScrollIndicator={false} style={s.filterRow}
        contentContainerStyle={{ paddingHorizontal: 12, gap: 8 }}>
        {filters.map(([k, label]) => (
          <TouchableOpacity key={k || 'all'}
            style={[s.filterChip, status === k && s.filterOn]}
            onPress={() => setStatus(k)}>
            <Text style={[s.filterTxt, status === k && { color: '#0D1126', fontWeight: 'bold' }]}>{label}</Text>
          </TouchableOpacity>
        ))}
      </ScrollView>

      {leads === null ? (
        <Center><ActivityIndicator size="large" color={theme.gold} /></Center>
      ) : error ? (
        <Center><Text style={{ color: '#e5484d' }}>{error}</Text></Center>
      ) : (
        <FlatList
          data={leads}
          keyExtractor={(item, i) => String(item.id || i)}
          contentContainerStyle={{ padding: 12, paddingTop: 4 }}
          refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={theme.gold} />}
          onEndReached={loadMore}
          onEndReachedThreshold={0.4}
          ListHeaderComponent={
            <Text style={s.count}>
              {t('total')}: {total ?? leads.length}
              {query || status ? ` · ${leads.length}` : ''}
            </Text>
          }
          ListEmptyComponent={
            <Center><Text style={{ color: theme.sub }}>{query || status ? t('noResults') : t('noLeads')}</Text></Center>
          }
          ListFooterComponent={
            loadingMore ? <ActivityIndicator color={theme.gold} style={{ marginVertical: 16 }} />
              : hasMore ? (
                <TouchableOpacity style={s.moreBtn} onPress={loadMore}>
                  <Text style={{ color: theme.chipTxt }}>{t('loadMore')}</Text>
                </TouchableOpacity>
              ) : <View style={{ height: 90 }} />
          }
          renderItem={({ item, index }) => (
            <TouchableOpacity style={s.card} onPress={() => router.push({
              pathname: `/lead/${item.id}`,
              params: { name: item.name || '', phone: item.phone || '', status: item.status || 'new', source: item.source || '' },
            })}>
              <View style={s.numBox}><Text style={s.numTxt}>{index + 1}</Text></View>
              <View style={s.avatar}><Text style={s.avatarTxt}>{(item.name || '?').charAt(0).toUpperCase()}</Text></View>
              <View style={{ flex: 1 }}>
                <Text style={s.name}>{item.name || '—'}</Text>
                <Text style={s.phone}>{item.phone || ''}</Text>
                {item.created_at ? <Text style={s.date}>{t('added')}: {fmtDate(item.created_at)}</Text> : null}
              </View>
              <View style={s.chip}><Text style={s.chipTxt}>{item.status ? t('st_' + item.status) : t('st_new')}</Text></View>
            </TouchableOpacity>
          )}
        />
      )}
    </View>
  );
}

function Center({ children }) {
  return <View style={{ flex: 1, minHeight: 240, justifyContent: 'center', alignItems: 'center' }}>{children}</View>;
}

const styles = (c) => StyleSheet.create({
  searchWrap: { flexDirection: 'row', alignItems: 'center', margin: 12, marginBottom: 8 },
  search: { flex: 1, backgroundColor: c.card, color: c.text, borderRadius: 10, paddingHorizontal: 14, paddingVertical: 10, borderWidth: 1, borderColor: c.border },
  clear: { position: 'absolute', insetInlineEnd: 12, padding: 6 },
  filterRow: { maxHeight: 42, marginBottom: 4 },
  filterChip: { backgroundColor: c.card, borderWidth: 1, borderColor: c.border, borderRadius: 16, paddingHorizontal: 14, paddingVertical: 6, height: 32 },
  filterOn: { backgroundColor: c.gold, borderColor: c.gold },
  filterTxt: { color: c.sub, fontSize: 12 },
  count: { color: c.sub, fontSize: 12, marginBottom: 8, marginHorizontal: 4 },
  card: { flexDirection: 'row', alignItems: 'center', backgroundColor: c.card, borderRadius: 12, padding: 12, marginBottom: 8, elevation: 1 },
  numBox: { minWidth: 28, height: 28, borderRadius: 8, backgroundColor: c.chip, justifyContent: 'center', alignItems: 'center', marginEnd: 8, paddingHorizontal: 6 },
  numTxt: { color: c.chipTxt, fontSize: 12, fontWeight: 'bold' },
  avatar: { width: 44, height: 44, borderRadius: 22, backgroundColor: c.gold, justifyContent: 'center', alignItems: 'center', marginEnd: 12 },
  avatarTxt: { color: '#0D1126', fontWeight: 'bold', fontSize: 18 },
  name: { fontWeight: 'bold', fontSize: 15, color: c.text },
  phone: { color: c.sub },
  date: { color: c.muted, fontSize: 12 },
  chip: { backgroundColor: c.chip, borderRadius: 12, paddingHorizontal: 10, paddingVertical: 4 },
  chipTxt: { fontSize: 11, color: c.chipTxt },
  moreBtn: { backgroundColor: c.card, borderRadius: 10, padding: 14, alignItems: 'center', marginTop: 4, marginBottom: 90 },
});
