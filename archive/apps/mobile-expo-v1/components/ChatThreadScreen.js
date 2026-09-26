import { useState, useEffect, useCallback, useRef } from 'react';
import {
  View, Text, FlatList, TextInput, TouchableOpacity, Keyboard,
  ActivityIndicator, KeyboardAvoidingView, Platform, StyleSheet, Alert,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useHeaderHeight } from '@react-navigation/elements';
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
function dayLabel(iso) {
  try {
    const d = new Date(iso);
    const today = new Date();
    const y = new Date(); y.setDate(today.getDate() - 1);
    const same = (a, b) => a.toDateString() === b.toDateString();
    if (same(d, today)) return 'النهاردة';
    if (same(d, y)) return 'إمبارح';
    return `${String(d.getDate()).padStart(2, '0')}/${String(d.getMonth() + 1).padStart(2, '0')}`;
  } catch { return ''; }
}

// ─── علامات الحالة — نفس واتساب ونفس شاشة الويب بالظبط ───
//   ✓        اتبعتت للسيرفر
//   ✓✓ رمادي وصلت لجهاز المستلم
//   ✓✓ أزرق  فتح المحادثة وشافها
function Ticks({ item }) {
  if (item.read_at) return <Text style={[s0.tick, { color: '#34B7F1' }]}>✓✓</Text>;
  if (item.delivered_at) return <Text style={[s0.tick, { color: 'rgba(13,17,38,0.45)' }]}>✓✓</Text>;
  return <Text style={[s0.tick, { color: 'rgba(13,17,38,0.45)' }]}>✓</Text>;
}

// أعمدة الموجة الصوتية — أطوال ثابتة عشان الشكل يفضل مستقر بين
// إعادات الرسم. لو كانت عشوائية، الموجة كانت هترقص كل ثانية.
const WAVE = [7, 12, 18, 10, 22, 14, 9, 17, 24, 13, 8, 19, 15, 11, 21, 9, 16, 12, 7, 14];

/* فقاعة رسالة صوتية بشكل واتساب: زر تشغيل دائري + أعمدة موجة
 * بتتلوّن مع التقدّم + المدة.
 * ⚠️ بيتـ**رسم** بشرط (لو المكتبة موجودة)، مش بينده هوكاته بشرط. */
function VoiceBubble({ url, mine, theme, durationSec }) {
  const player = Audio.useAudioPlayer(url);
  const status = Audio.useAudioPlayerStatus(player);
  const dur = status.duration || durationSec || 0;
  const progress = dur > 0 ? Math.min(1, (status.currentTime || 0) / dur) : 0;
  const activeIdx = Math.round(progress * WAVE.length);
  const dim = mine ? 'rgba(13,17,38,0.28)' : 'rgba(255,255,255,0.28)';
  const lit = mine ? '#0D1126' : theme.gold;

  return (
    <View style={s0.voiceRow}>
      <TouchableOpacity
        style={[s0.playBtn, { backgroundColor: mine ? 'rgba(13,17,38,0.14)' : 'rgba(255,255,255,0.10)' }]}
        onPress={() => { status.playing ? player.pause() : player.play(); }}
        hitSlop={{ top: 8, bottom: 8, left: 8, right: 8 }}
      >
        <Text style={{ fontSize: 15, color: lit }}>{status.playing ? '❚❚' : '▶'}</Text>
      </TouchableOpacity>

      <View style={s0.waveWrap}>
        <View style={s0.waveBars}>
          {WAVE.map((h, i) => (
            <View key={i} style={[s0.bar, { height: h, backgroundColor: i < activeIdx ? lit : dim }]} />
          ))}
        </View>
        <Text style={[s0.voiceDur, { color: mine ? 'rgba(13,17,38,0.6)' : theme.muted }]}>
          {fmtDur(status.currentTime || dur)}
        </Text>
      </View>
    </View>
  );
}

function VoiceFallback({ mine, styles }) {
  return <Text style={mine ? styles.bubbleTxtMine : styles.bubbleTxt}>🎙️ رسالة صوتية</Text>;
}

/* زرار المايك — كل منطق التسجيل متعزّل هنا، وبيترسم بس لو المكتبة
 * موجودة. دوسة تبدأ، دوسة تانية توقف وتبعت. */
function MicButton({ onSend, disabled, t, styles, onRecordingChange }) {
  const recorder = Audio.useAudioRecorder(Audio.RecordingPresets.HIGH_QUALITY);
  const recState = Audio.useAudioRecorderState(recorder);
  const [seconds, setSeconds] = useState(0);
  const timerRef = useRef(null);

  useEffect(() => () => clearInterval(timerRef.current), []);
  useEffect(() => {
    if (onRecordingChange) onRecordingChange(recState.isRecording, seconds);
  }, [recState.isRecording, seconds, onRecordingChange]);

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
    <TouchableOpacity
      style={[styles.roundBtn, recState.isRecording && styles.roundBtnRec]}
      onPress={toggle}
      disabled={disabled}
      activeOpacity={0.8}
    >
      <Text style={{ fontSize: 19 }}>{recState.isRecording ? '⏹' : '🎙️'}</Text>
    </TouchableOpacity>
  );
}

// ⚠️ نفس قرار السيرفر: آخر ٢٤ ساعة بس (`/api/chat/messages/<id>`).
export default function ChatThreadScreen({ otherId }) {
  const { theme, t } = usePrefs();
  const insets = useSafeAreaInsets();
  const headerHeight = useHeaderHeight();
  const s = styles(theme);

  const [messages, setMessages] = useState(null);
  const [text, setText] = useState('');
  const [sending, setSending] = useState(false);
  const [kbOpen, setKbOpen] = useState(false);
  const [rec, setRec] = useState({ on: false, secs: 0 });
  const listRef = useRef(null);

  // ⚠️ لما الكيبورد يفتح، `insets.bottom` بيزوّد مسافة زيادة تحت
  // الشريط — الكيبورد نفسه بقى هو اللي بيغطي المنطقة الآمنة.
  useEffect(() => {
    const showEvt = Platform.OS === 'ios' ? 'keyboardWillShow' : 'keyboardDidShow';
    const hideEvt = Platform.OS === 'ios' ? 'keyboardWillHide' : 'keyboardDidHide';
    const a = Keyboard.addListener(showEvt, () => setKbOpen(true));
    const b = Keyboard.addListener(hideEvt, () => setKbOpen(false));
    return () => { a.remove(); b.remove(); };
  }, []);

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

  const onRecChange = useCallback((on, secs) => {
    setRec((p) => (p.on === on && p.secs === secs ? p : { on, secs }));
  }, []);

  if (messages === null) {
    return <View style={s.center}><ActivityIndicator size="large" color={theme.gold} /></View>;
  }

  const hasText = !!text.trim();

  return (
    <KeyboardAvoidingView
      style={{ flex: 1, backgroundColor: theme.bg }}
      behavior={Platform.OS === 'ios' ? 'padding' : 'height'}
      /* ⚠️ من غير الإزاحة دي الشريط بيفضل **تحت** الكيبورد على
         الآيفون — الشاشة جوّه Stack ليها هيدر، والـKeyboardAvoidingView
         مابيحسبش ارتفاعه لوحده. ده كان سبب «الشات مش ظاهر». */
      keyboardVerticalOffset={Platform.OS === 'ios' ? headerHeight : 0}
    >
      <FlatList
        ref={listRef}
        data={messages}
        keyExtractor={(it, i) => String(it.id || i)}
        contentContainerStyle={{
          paddingHorizontal: 10,
          paddingVertical: 12,
          flexGrow: 1,
          justifyContent: messages.length ? 'flex-start' : 'center',
        }}
        onContentSizeChange={() => listRef.current?.scrollToEnd?.({ animated: false })}
        keyboardDismissMode="interactive"
        ListEmptyComponent={<Text style={{ color: theme.sub, textAlign: 'center' }}>{t('noMessages')}</Text>}
        renderItem={({ item, index }) => {
          const mine = item.sender_id !== otherId;
          const prev = index > 0 ? messages[index - 1] : null;
          const showDay = !prev
            || new Date(prev.created_at).toDateString() !== new Date(item.created_at).toDateString();
          return (
            <>
              {showDay ? (
                <View style={s.dayWrap}>
                  <Text style={s.dayChip}>{dayLabel(item.created_at)}</Text>
                </View>
              ) : null}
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
                    <Text style={[s.time, mine && s.timeMine]}>{fmtTime(item.created_at)}</Text>
                    {mine ? <Ticks item={item} /> : null}
                  </View>
                </View>
              </View>
            </>
          );
        }}
      />

      <View style={[s.inputBar, { paddingBottom: kbOpen ? 8 : Math.max(insets.bottom, 8) }]}>
        {rec.on ? (
          <View style={s.recPill}>
            <View style={s.recDot} />
            <Text style={s.recTxt}>{t('recording')} · {fmtDur(rec.secs)}</Text>
          </View>
        ) : (
          <TextInput
            style={s.input}
            value={text}
            onChangeText={setText}
            placeholder={t('typeMessage')}
            placeholderTextColor={theme.muted}
            multiline
          />
        )}

        {/* زرار الإرسال بيظهر أول ما تكتب أي حرف — دائري وواضح
            زي واتساب، والمايك مكانه لما مفيش نص. */}
        {hasText ? (
          <TouchableOpacity style={s.sendBtn} onPress={send} disabled={sending} activeOpacity={0.8}>
            {sending
              ? <ActivityIndicator color="#0D1126" size="small" />
              : <Text style={s.sendIcon}>➤</Text>}
          </TouchableOpacity>
        ) : audioAvailable ? (
          <MicButton onSend={sendVoice} disabled={sending} t={t} styles={s} onRecordingChange={onRecChange} />
        ) : null}
      </View>
    </KeyboardAvoidingView>
  );
}

const s0 = StyleSheet.create({
  tick: { fontSize: 11, fontWeight: '700', marginInlineStart: 4, letterSpacing: -1.5 },
  voiceRow: { flexDirection: 'row', alignItems: 'center', minWidth: 190, paddingVertical: 3, gap: 10 },
  playBtn: { width: 34, height: 34, borderRadius: 17, justifyContent: 'center', alignItems: 'center' },
  waveWrap: { flex: 1 },
  waveBars: { flexDirection: 'row', alignItems: 'center', height: 26, gap: 2.5 },
  bar: { width: 2.5, borderRadius: 2 },
  voiceDur: { fontSize: 11, marginTop: 2 },
});

const styles = (c) => StyleSheet.create({
  center: { flex: 1, minHeight: 300, justifyContent: 'center', alignItems: 'center' },

  dayWrap: { alignItems: 'center', marginVertical: 10 },
  dayChip: {
    fontSize: 11, color: c.sub, backgroundColor: c.card,
    paddingHorizontal: 12, paddingVertical: 4, borderRadius: 12, overflow: 'hidden',
  },

  bubbleRow: { flexDirection: 'row', marginBottom: 6 },
  bubbleRowMine: { justifyContent: 'flex-end' },
  bubble: {
    maxWidth: '80%', borderRadius: 18, paddingHorizontal: 12, paddingVertical: 8,
    shadowColor: '#000', shadowOpacity: 0.18, shadowRadius: 3,
    shadowOffset: { width: 0, height: 1 }, elevation: 2,
  },
  bubbleTheirs: { backgroundColor: c.card, borderBottomStartRadius: 5 },
  bubbleMine: { backgroundColor: c.gold, borderBottomEndRadius: 5 },
  bubbleTxt: { color: c.text, fontSize: 15, lineHeight: 21 },
  bubbleTxtMine: { color: '#0D1126', fontSize: 15, lineHeight: 21 },

  metaRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'flex-end', marginTop: 2 },
  time: { fontSize: 10, color: c.muted },
  timeMine: { color: 'rgba(13,17,38,0.5)' },

  inputBar: {
    flexDirection: 'row', alignItems: 'flex-end', gap: 8,
    paddingHorizontal: 10, paddingTop: 8,
    backgroundColor: c.card, borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: c.border,
  },
  input: {
    flex: 1, minHeight: 44, maxHeight: 120, backgroundColor: c.bg,
    borderRadius: 22, paddingHorizontal: 16, paddingTop: 11, paddingBottom: 11,
    color: c.text, fontSize: 15,
  },
  recPill: {
    flex: 1, minHeight: 44, flexDirection: 'row', alignItems: 'center', gap: 8,
    backgroundColor: c.bg, borderRadius: 22, paddingHorizontal: 16,
  },
  recDot: { width: 9, height: 9, borderRadius: 5, backgroundColor: '#e5484d' },
  recTxt: { color: c.text, fontSize: 14 },

  sendBtn: {
    width: 44, height: 44, borderRadius: 22, backgroundColor: c.gold,
    justifyContent: 'center', alignItems: 'center',
    shadowColor: '#000', shadowOpacity: 0.25, shadowRadius: 4,
    shadowOffset: { width: 0, height: 2 }, elevation: 3,
  },
  sendIcon: { color: '#0D1126', fontSize: 19, fontWeight: 'bold', transform: [{ scaleX: -1 }] },
  roundBtn: {
    width: 44, height: 44, borderRadius: 22, backgroundColor: c.gold,
    justifyContent: 'center', alignItems: 'center',
    shadowColor: '#000', shadowOpacity: 0.25, shadowRadius: 4,
    shadowOffset: { width: 0, height: 2 }, elevation: 3,
  },
  roundBtnRec: { backgroundColor: '#e5484d' },
});
