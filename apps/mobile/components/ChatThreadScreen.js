import { useState, useEffect, useCallback, useRef } from 'react';
import {
  View, Text, FlatList, TextInput, TouchableOpacity,
  ActivityIndicator, KeyboardAvoidingView, Platform, StyleSheet, Alert,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { Api, BASE_URL } from '../lib/api';
import { usePrefs } from '../lib/prefs';
import { Audio, audioAvailable } from '../lib/audio-safe';

function fmtTime(iso) {
  if (!iso) return '';
  try {
    const d = new Date(iso);
    const p = (n) => String(n).padStart(2, '0');
    return `${p(d.getHours())}:${p(d.getMinutes())}`;
  } catch { return ''; }
}
function fmtDur(sec) {
  sec = Math.max(0, Math.round(sec || 0));
  const m = Math.floor(sec / 60), s = sec % 60;
  return `${m}:${String(s).padStart(2, '0')}`;
}

// ─── علامات الحالة — نفس واتساب ونفس شاشة الويب بالظبط ───
//   ✓        اتبعتت للسيرفر
//   ✓✓ رمادي وصلت لجهاز المستلم
//   ✓✓ أزرق  فتح المحادثة وشافها
function Ticks({ item }) {
  if (item.read_at) return <Text style={[s0.tick, { color: '#53bdeb' }]}>✓✓</Text>;
  if (item.delivered_at) return <Text style={[s0.tick, { opacity: 0.75 }]}>✓✓</Text>;
  return <Text style={[s0.tick, { opacity: 0.6 }]}>✓</Text>;
}

/* فقاعة رسالة صوتية — زر تشغيل + شريط تقدّم + المدة، شكل واتساب.
 * ⚠️ الكومبوننت ده بيتـ**رسم** بشرط (لو المكتبة موجودة)، مش بينده
 * هوكاته بشرط — عشان كده الهوكس هنا آمنة. */
function VoiceBubble({ url, mine, theme, durationSec }) {
  const player = Audio.useAudioPlayer(url);
  const status = Audio.useAudioPlayerStatus(player);
  const dur = status.duration || durationSec || 0;
  const progress = dur > 0 ? Math.min(1, (status.currentTime || 0) / dur) : 0;
  return (
    <TouchableOpacity
      style={s0.voiceRow}
      onPress={() => { status.playing ? player.pause() : player.play(); }}
    >
      <View style={[s0.playBtn, { backgroundColor: mine ? 'rgba(13,17,38,0.15)' : theme.gold }]}>
        <Text style={{ fontSize: 14, color: '#0D1126' }}>{status.playing ? '⏸' : '▶'}</Text>
      </View>
      <View style={s0.waveWrap}>
        <View style={s0.waveTrack}>
          <View style={[s0.waveFill, { width: `${progress * 100}%`, backgroundColor: mine ? '#0D1126' : theme.gold }]} />
        </View>
        <Text style={[s0.voiceDur, mine && { color: '#0D1126' }]}>
          {fmtDur(status.currentTime || dur)}
        </Text>
      </View>
    </TouchableOpacity>
  );
}

// نص بديل لما المكتبة مش متاحة — الرسالة تفضل باينة إنها صوتية
function VoiceFallback({ mine, styles }) {
  return <Text style={mine ? styles.bubbleTxtMine : styles.bubbleTxt}>🎙️ رسالة صوتية</Text>;
}

/* زرار المايك — كل منطق التسجيل متعزّل هنا، وبيترسم بس لو المكتبة
 * موجودة. دوسة تبدأ، دوسة تانية توقف وتبعت. */
function MicButton({ onSend, disabled, theme, t, styles }) {
  const recorder = Audio.useAudioRecorder(Audio.RecordingPresets.HIGH_QUALITY);
  const recState = Audio.useAudioRecorderState(recorder);
  const [seconds, setSeconds] = useState(0);
  const timerRef = useRef(null);

  useEffect(() => () => clearInterval(timerRef.current), []);

  async function toggle() {
    try {
      if (recState.isRecording) {
        await recorder.stop();
        clearInterval(timerRef.current);
        const uri = recorder.uri;
        const dur = seconds;
        setSeconds(0);
        if (uri) await onSend(uri, dur);
        return;
      }
      const perm = await Audio.AudioModule.requestRecordingPermissionsAsync();
      if (!perm.granted) {
        Alert.alert(t('error'), t('micPermissionNeeded'));
        return;
      }
      await Audio.setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true });
      await recorder.prepareToRecordAsync();
      recorder.record();
      setSeconds(0);
      timerRef.current = setInterval(() => setSeconds((x) => x + 1), 1000);
    } catch (e) {
      clearInterval(timerRef.current);
      setSeconds(0);
      Alert.alert(t('error'), String((e && e.message) || e));
    }
  }

  return (
    <>
      {recState.isRecording ? (
        <View style={styles.recordingWrap}>
          <View style={styles.recDot} />
          <Text style={styles.recordingTxt}>{t('recording')} · {fmtDur(seconds)}</Text>
        </View>
      ) : null}
      <TouchableOpacity
        style={[styles.micBtn, recState.isRecording && styles.micBtnActive]}
        onPress={toggle}
        disabled={disabled}
      >
        <Text style={{ fontSize: 20 }}>{recState.isRecording ? '⏹' : '🎙️'}</Text>
      </TouchableOpacity>
    </>
  );
}

// ⚠️ نفس قرار السيرفر: آخر ٢٤ ساعة بس (`/api/chat/messages/<id>`).
export default function ChatThreadScreen({ otherId }) {
  const { theme, t } = usePrefs();
  const insets = useSafeAreaInsets();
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

  const scrollSoon = () =>
    setTimeout(() => listRef.current?.scrollToEnd?.({ animated: true }), 100);

  async function send() {
    const content = text.trim();
    if (!content || sending) return;
    setText('');
    setSending(true);
    try {
      await Api.chatSend(otherId, content);
      await load();
      scrollSoon();
    } catch {
      setText(content);   // نرجّع النص عشان المستخدم مايفقدش اللي كتبه
      Alert.alert(t('error'), t('sendFailed'));
    } finally {
      setSending(false);
    }
  }

  async function sendVoice(uri, dur) {
    setSending(true);
    try {
      await Api.chatSendVoice(otherId, uri, dur);
      await load();
      scrollSoon();
    } catch {
      Alert.alert(t('error'), t('voiceSendFailed'));
    } finally {
      setSending(false);
    }
  }

  if (messages === null) {
    return <View style={s.center}><ActivityIndicator size="large" color={theme.gold} /></View>;
  }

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
                {item.content ? (
                  <Text style={mine ? s.bubbleTxtMine : s.bubbleTxt}>{item.content}</Text>
                ) : null}
                {item.file_url && !item.content ? (
                  <Text style={mine ? s.bubbleTxtMine : s.bubbleTxt}>📎 {item.file_name || t('chat')}</Text>
                ) : null}
                {item.voice_url ? (
                  audioAvailable
                    ? <VoiceBubble url={`${BASE_URL}${item.voice_url}`} mine={mine} theme={theme} durationSec={item.voice_duration_sec} />
                    : <VoiceFallback mine={mine} styles={s} />
                ) : null}
                <View style={s.metaRow}>
                  <Text style={[s.time, mine && { color: 'rgba(13,17,38,0.65)' }]}>{fmtTime(item.created_at)}</Text>
                  {mine ? <Ticks item={item} /> : null}
                </View>
              </View>
            </View>
          );
        }}
      />
      <View style={[s.inputRow, { paddingBottom: Math.max(insets.bottom, 10) }]}>
        <TextInput
          style={s.input}
          value={text}
          onChangeText={setText}
          placeholder={t('typeMessage')}
          placeholderTextColor={theme.muted}
          multiline
        />
        {text.trim() ? (
          <TouchableOpacity style={s.sendBtn} onPress={send} disabled={sending}>
            {sending ? <ActivityIndicator color="#0D1126" size="small" /> : <Text style={s.sendTxt}>{t('send')}</Text>}
          </TouchableOpacity>
        ) : audioAvailable ? (
          <MicButton onSend={sendVoice} disabled={sending} theme={theme} t={t} styles={s} />
        ) : null}
      </View>
    </KeyboardAvoidingView>
  );
}

const s0 = StyleSheet.create({
  tick: { fontSize: 12, fontWeight: '700', marginInlineStart: 4 },
  voiceRow: { flexDirection: 'row', alignItems: 'center', minWidth: 160, paddingVertical: 2, gap: 8 },
  playBtn: { width: 30, height: 30, borderRadius: 15, justifyContent: 'center', alignItems: 'center' },
  waveWrap: { flex: 1 },
  waveTrack: { height: 3, borderRadius: 2, backgroundColor: 'rgba(150,150,150,0.35)', overflow: 'hidden' },
  waveFill: { height: 3, borderRadius: 2 },
  voiceDur: { fontSize: 11, marginTop: 3, color: '#666' },
});

const styles = (c) => StyleSheet.create({
  center: { flex: 1, minHeight: 300, justifyContent: 'center', alignItems: 'center' },
  bubbleRow: { flexDirection: 'row', marginBottom: 8 },
  bubbleRowMine: { justifyContent: 'flex-end' },
  bubble: { maxWidth: '78%', borderRadius: 14, paddingHorizontal: 12, paddingVertical: 8 },
  bubbleTheirs: { backgroundColor: c.card, borderBottomStartRadius: 2 },
  bubbleMine: { backgroundColor: c.gold, borderBottomEndRadius: 2 },
  bubbleTxt: { color: c.text, fontSize: 14 },
  bubbleTxtMine: { color: '#0D1126', fontSize: 14 },
  metaRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'flex-end', marginTop: 3 },
  time: { fontSize: 10, color: c.muted },
  inputRow: { flexDirection: 'row', alignItems: 'flex-end', padding: 10, borderTopWidth: 1, borderTopColor: c.border, backgroundColor: c.card, gap: 8 },
  input: { flex: 1, maxHeight: 100, backgroundColor: c.bg, borderRadius: 20, paddingHorizontal: 14, paddingVertical: 10, color: c.text },
  recordingWrap: { flex: 1, flexDirection: 'row', alignItems: 'center', backgroundColor: c.bg, borderRadius: 20, paddingHorizontal: 14, paddingVertical: 10, gap: 8 },
  recDot: { width: 10, height: 10, borderRadius: 5, backgroundColor: '#e5484d' },
  recordingTxt: { color: c.text, fontSize: 13 },
  sendBtn: { backgroundColor: c.gold, borderRadius: 20, paddingHorizontal: 16, paddingVertical: 10, justifyContent: 'center', alignItems: 'center' },
  sendTxt: { color: '#0D1126', fontWeight: 'bold' },
  micBtn: { width: 42, height: 42, borderRadius: 21, backgroundColor: c.gold, justifyContent: 'center', alignItems: 'center' },
  micBtnActive: { backgroundColor: '#e5484d' },
});
