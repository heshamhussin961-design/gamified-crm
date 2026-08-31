import { useState, useEffect, useCallback, useRef } from 'react';
import {
  View, Text, FlatList, TextInput, TouchableOpacity,
  ActivityIndicator, KeyboardAvoidingView, Platform, StyleSheet,
} from 'react-native';
import { Api } from '../lib/api';
import { usePrefs } from '../lib/prefs';

function fmtTime(iso) {
  if (!iso) return '';
  try {
    const d = new Date(iso);
    const p = (n) => String(n).padStart(2, '0');
    return `${p(d.getHours())}:${p(d.getMinutes())}`;
  } catch { return ''; }
}

// ⚠️ نفس قرار السيرفر: آخر ٢٤ ساعة بس (`/api/chat/messages/<id>`)،
// مفيش صفحات قديمة تتحمّل هنا — اتفاق متعمّد مع شاشة الويب.
export default function ChatThreadScreen({ otherId, otherName }) {
  const { theme, t } = usePrefs();
  const s = styles(theme);
  const [messages, setMessages] = useState(null);
  const [text, setText] = useState('');
  const [sending, setSending] = useState(false);
  const listRef = useRef(null);

  const load = useCallback(async () => {
    try {
      const { messages: m } = await Api.chatMessages(otherId);
      setMessages(m);
    } catch { setMessages((prev) => prev || []); }
  }, [otherId]);

  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    const id = setInterval(load, 5000);
    return () => clearInterval(id);
  }, [load]);

  async function send() {
    const content = text.trim();
    if (!content || sending) return;
    setText('');
    setSending(true);
    try {
      await Api.chatSend(otherId, content);
      await load();
      setTimeout(() => listRef.current?.scrollToEnd?.({ animated: true }), 100);
    } catch {
      setText(content);  // نرجّع النص عشان المستخدم مايفقدش اللي كتبه
    } finally {
      setSending(false);
    }
  }

  if (messages === null) return <View style={s.center}><ActivityIndicator size="large" color={theme.gold} /></View>;

  return (
    <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
      <FlatList
        ref={listRef}
        data={messages}
        keyExtractor={(it, i) => String(it.id || i)}
        contentContainerStyle={{ padding: 12, flexGrow: 1, justifyContent: messages.length ? 'flex-start' : 'center' }}
        onContentSizeChange={() => listRef.current?.scrollToEnd?.({ animated: false })}
        ListEmptyComponent={<Text style={{ color: theme.sub, textAlign: 'center' }}>{t('noMessages')}</Text>}
        renderItem={({ item }) => {
          const mine = item.sender_id !== otherId;
          return (
            <View style={[s.bubbleRow, mine ? s.bubbleRowMine : null]}>
              <View style={[s.bubble, mine ? s.bubbleMine : s.bubbleTheirs]}>
                {item.content ? <Text style={mine ? s.bubbleTxtMine : s.bubbleTxt}>{item.content}</Text> : null}
                {item.file_url && !item.content ? <Text style={mine ? s.bubbleTxtMine : s.bubbleTxt}>📎 {item.file_name || t('chat')}</Text> : null}
                {item.voice_url ? <Text style={mine ? s.bubbleTxtMine : s.bubbleTxt}>🎙️</Text> : null}
                <Text style={[s.time, mine && { color: 'rgba(255,255,255,0.7)' }]}>{fmtTime(item.created_at)}</Text>
              </View>
            </View>
          );
        }}
      />
      <View style={s.inputRow}>
        <TextInput
          style={s.input}
          value={text}
          onChangeText={setText}
          placeholder={t('typeMessage')}
          placeholderTextColor={theme.muted}
          multiline
        />
        <TouchableOpacity style={s.sendBtn} onPress={send} disabled={sending || !text.trim()}>
          {sending ? <ActivityIndicator color="#0D1126" size="small" /> : <Text style={s.sendTxt}>{t('send')}</Text>}
        </TouchableOpacity>
      </View>
    </KeyboardAvoidingView>
  );
}

const styles = (c) => StyleSheet.create({
  center: { flex: 1, minHeight: 300, justifyContent: 'center', alignItems: 'center' },
  bubbleRow: { flexDirection: 'row', marginBottom: 8 },
  bubbleRowMine: { justifyContent: 'flex-end' },
  bubble: { maxWidth: '78%', borderRadius: 14, paddingHorizontal: 12, paddingVertical: 8 },
  bubbleTheirs: { backgroundColor: c.card, borderBottomStartRadius: 2 },
  bubbleMine: { backgroundColor: c.gold, borderBottomEndRadius: 2 },
  bubbleTxt: { color: c.text, fontSize: 14 },
  bubbleTxtMine: { color: '#0D1126', fontSize: 14 },
  time: { fontSize: 10, color: c.muted, marginTop: 3, textAlign: 'right' },
  inputRow: { flexDirection: 'row', alignItems: 'flex-end', padding: 10, borderTopWidth: 1, borderTopColor: c.border, backgroundColor: c.card, gap: 8 },
  input: { flex: 1, maxHeight: 100, backgroundColor: c.bg, borderRadius: 20, paddingHorizontal: 14, paddingVertical: 10, color: c.text },
  sendBtn: { backgroundColor: c.gold, borderRadius: 20, paddingHorizontal: 16, paddingVertical: 10, justifyContent: 'center', alignItems: 'center' },
  sendTxt: { color: '#0D1126', fontWeight: 'bold' },
});
