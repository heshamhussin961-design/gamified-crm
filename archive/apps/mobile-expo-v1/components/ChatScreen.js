import { useState, useEffect, useCallback } from 'react';
import { View, Text, FlatList, TouchableOpacity, ActivityIndicator, RefreshControl, StyleSheet } from 'react-native';
import { useRouter } from 'expo-router';
import { Api } from '../lib/api';
import { usePrefs } from '../lib/prefs';

// ⚠️ مطابق لسلوك السيرفر: `/api/chat/conversations` بيرجّع كل
// الموظفين النشطين، مش بس اللي عندك رسالة معاهم — نفس شاشة الويب.
export default function ChatScreen() {
  const router = useRouter();
  const { theme, t } = usePrefs();
  const s = styles(theme);
  const [convs, setConvs] = useState(null);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    try { setConvs(await Api.chatConversations()); } catch { setConvs([]); }
  }, []);
  useEffect(() => { load(); }, [load]);
  // بوليينج بسيط — نفس فكرة notify-poll.js في الويب، بس هنا الشاشة
  // مش مفتوحة طول الوقت زي التاب، فمفيش داعي لصوت هنا؛ الصوت/الإشعار
  // وقت الخلفية شغله الـPush مش البوليينج.
  useEffect(() => {
    const id = setInterval(load, 15000);
    return () => clearInterval(id);
  }, [load]);
  async function onRefresh() { setRefreshing(true); await load(); setRefreshing(false); }

  if (convs === null) return <View style={s.center}><ActivityIndicator size="large" color={theme.gold} /></View>;

  return (
    <FlatList
      data={convs}
      keyExtractor={(it) => String(it.id)}
      contentContainerStyle={{ padding: 12 }}
      refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} />}
      ListEmptyComponent={<View style={s.center}><Text style={{ color: theme.sub }}>{t('noConversations')}</Text></View>}
      renderItem={({ item }) => (
        <TouchableOpacity style={s.card} onPress={() => router.push(`/chat/${item.id}?name=${encodeURIComponent(item.full_name || '')}`)}>
          <View style={s.avatarWrap}>
            <View style={[s.avatar, { backgroundColor: item.avatar_color || theme.gold }]}>
              <Text style={s.avatarTxt}>{(item.full_name || '?').charAt(0).toUpperCase()}</Text>
            </View>
            {item.is_online ? <View style={s.onlineDot} /> : null}
          </View>
          <View style={{ flex: 1, minWidth: 0 }}>
            <Text style={s.name} numberOfLines={1}>{item.full_name}</Text>
            <Text style={s.preview} numberOfLines={1}>
              {item.last_from_me ? `${t('send')}: ` : ''}{item.last_message || ''}
            </Text>
          </View>
        </TouchableOpacity>
      )}
    />
  );
}

const styles = (c) => StyleSheet.create({
  center: { flex: 1, minHeight: 300, justifyContent: 'center', alignItems: 'center' },
  card: { flexDirection: 'row', alignItems: 'center', backgroundColor: c.card, borderRadius: 12, padding: 12, marginBottom: 8, elevation: 1 },
  avatarWrap: { marginInlineEnd: 12 },
  avatar: { width: 44, height: 44, borderRadius: 22, justifyContent: 'center', alignItems: 'center' },
  avatarTxt: { color: '#0D1126', fontWeight: 'bold', fontSize: 16 },
  onlineDot: { position: 'absolute', bottom: 0, insetInlineEnd: 0, width: 12, height: 12, borderRadius: 6, backgroundColor: '#22c55e', borderWidth: 2, borderColor: c.card },
  name: { fontWeight: 'bold', color: c.text, fontSize: 15 },
  preview: { color: c.sub, fontSize: 13, marginTop: 2 },
});
