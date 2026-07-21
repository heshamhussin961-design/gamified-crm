import { useState, useEffect } from 'react';
import {
  View, Text, ScrollView, ActivityIndicator, TouchableOpacity,
  StyleSheet, Alert, Switch, Image, Modal, TextInput,
} from 'react-native';
import * as ImagePicker from 'expo-image-picker';
import * as Location from 'expo-location';
import { Api } from '../lib/api';
import { usePrefs } from '../lib/prefs';

export default function ProfileScreen() {
  const { theme, dark, toggleTheme, lang, setLang, t } = usePrefs();
  const [e, setE] = useState(null);
  const [att, setAtt] = useState(null);
  const [busy, setBusy] = useState(false);
  const [pwOpen, setPwOpen] = useState(false);
  const [pw1, setPw1] = useState('');
  const [pw2, setPw2] = useState('');
  const [pwBusy, setPwBusy] = useState(false);
  const [histOpen, setHistOpen] = useState(false);
  const [history, setHistory] = useState(null);

  useEffect(() => { Api.me().then(setE).catch(() => setE({})); loadAtt(); }, []);
  async function loadAtt() { try { setAtt(await Api.attStatus()); } catch { setAtt({}); } }

  async function toggleAtt() {
    setBusy(true);
    try {
      if (att?.isIn) {
        await Api.checkout();
      } else {
        // الحضور لازم يكون من المكتب — نجيب الموقع الأول
        const perm = await Location.requestForegroundPermissionsAsync();
        if (!perm.granted) {
          setBusy(false);
          return Alert.alert(t('error'), t('locationNeeded'));
        }
        const pos = await Location.getCurrentPositionAsync({
          accuracy: Location.Accuracy.High,
        });
        await Api.checkin({
          latitude: pos.coords.latitude,
          longitude: pos.coords.longitude,
          accuracy: pos.coords.accuracy,
        });
      }
      await loadAtt();
    } catch (err) {
      Alert.alert(t('error'), String(err.message || err));
      await loadAtt();
    } finally { setBusy(false); }
  }

  async function pickPhoto() {
    const perm = await ImagePicker.requestMediaLibraryPermissionsAsync();
    if (!perm.granted) return Alert.alert(t('error'), t('permissionNeeded'));

    const res = await ImagePicker.launchImageLibraryAsync({
      mediaTypes: ImagePicker.MediaTypeOptions.Images,
      allowsEditing: true,
      aspect: [1, 1],
      quality: 0.4,
      base64: true,
    });
    if (res.canceled || !res.assets?.[0]?.base64) return;

    const dataUrl = `data:image/jpeg;base64,${res.assets[0].base64}`;
    if (dataUrl.length > 400000) {
      return Alert.alert(t('error'), 'الصورة كبيرة — اختر صورة أصغر');
    }
    setBusy(true);
    try {
      await Api.updateProfile({ avatar: dataUrl });
      setE((p) => ({ ...p, avatar_url: dataUrl }));
      Alert.alert(t('done'), t('photoUpdated'));
    } catch (err) {
      Alert.alert(t('error'), String(err.message || err));
    } finally { setBusy(false); }
  }

  async function openHistory() {
    setHistOpen(true);
    if (history === null) {
      try { setHistory(await Api.attHistory(30)); } catch { setHistory([]); }
    }
  }
  async function savePassword() {
    if (pw1.length < 8) return Alert.alert(t('error'), t('passwordShort'));
    if (pw1 !== pw2) return Alert.alert(t('error'), t('passwordMismatch'));
    setPwBusy(true);
    try {
      await Api.changePassword(pw1);
      setPwOpen(false); setPw1(''); setPw2('');
      Alert.alert(t('done'), t('passwordUpdated'));
    } catch (err) {
      Alert.alert(t('error'), String(err.message || err));
    } finally { setPwBusy(false); }
  }

  const s = styles(theme);
  if (e === null) return <Center><ActivityIndicator size="large" color={theme.gold} /></Center>;
  const inNow = !!att?.isIn;

  return (
    <ScrollView contentContainerStyle={{ padding: 20 }}>
      <TouchableOpacity onPress={pickPhoto} disabled={busy}>
        {e.avatar_url
          ? <Image source={{ uri: e.avatar_url }} style={s.avatarImg} />
          : <View style={s.avatar}><Text style={s.avatarTxt}>{(e.full_name || '?').charAt(0).toUpperCase()}</Text></View>}
        <Text style={s.changePhoto}>{t('changePhoto')}</Text>
      </TouchableOpacity>

      <Text style={s.name}>{e.full_name || '—'}</Text>
      <Text style={s.role}>{e.title || e.role || ''}</Text>

      <Stat c={theme} label={t('level')} value={e.level ?? 0} />
      <Stat c={theme} label={t('xp')} value={e.total_xp ?? 0} />
      <Stat c={theme} label={t('coins')} value={e.syb_coins ?? 0} />
      <Stat c={theme} label={t('deals')} value={e.total_deals ?? 0} />
      <Stat c={theme} label={t('calls')} value={e.total_calls ?? 0} />
      <Stat c={theme} label={t('messages')} value={e.total_messages ?? 0} />

      {att?.record?.status ? (
        <View style={[s.row, { marginTop: 16 }]}>
          <Text style={s.rowLabel}>{t('checkIn')}</Text>
          <Text style={{
            color: att.record.status === 'late' ? '#e5484d' : '#22a745',
            fontWeight: 'bold',
          }}>
            {att.record.status === 'late' ? t('late') : t('onTime')}
          </Text>
        </View>
      ) : null}

      <TouchableOpacity style={[s.attBtn, { backgroundColor: inNow ? '#d33' : '#22a745' }]} onPress={toggleAtt} disabled={busy}>
        {busy ? <ActivityIndicator color="#fff" />
          : <Text style={s.attTxt}>{inNow ? t('checkOut') : t('checkIn')}</Text>}
      </TouchableOpacity>

      <Text style={s.section}>{t('settings')}</Text>

      <View style={s.row}>
        <Text style={s.rowLabel}>{t('darkMode')}</Text>
        <Switch value={dark} onValueChange={toggleTheme}
          trackColor={{ false: '#ccc', true: theme.gold }} thumbColor="#fff" />
      </View>

      <View style={s.row}>
        <Text style={s.rowLabel}>{t('language')}</Text>
        <View style={{ flexDirection: 'row', gap: 8 }}>
          <TouchableOpacity style={[s.langBtn, lang === 'ar' && s.langOn]}
            onPress={async () => { if (lang !== 'ar') { await setLang('ar'); Alert.alert(t('language'), t('restartNote')); } }}>
            <Text style={[s.langTxt, lang === 'ar' && s.langTxtOn]}>عربي</Text>
          </TouchableOpacity>
          <TouchableOpacity style={[s.langBtn, lang === 'en' && s.langOn]}
            onPress={async () => { if (lang !== 'en') { await setLang('en'); Alert.alert(t('language'), t('restartNote')); } }}>
            <Text style={[s.langTxt, lang === 'en' && s.langTxtOn]}>English</Text>
          </TouchableOpacity>
        </View>
      </View>

      <TouchableOpacity style={s.row} onPress={() => setPwOpen(true)}>
        <Text style={s.rowLabel}>{t('changePassword')}</Text>
        <Text style={{ color: theme.gold, fontSize: 18 }}>›</Text>
      </TouchableOpacity>

      <TouchableOpacity style={s.row} onPress={openHistory}>
        <Text style={s.rowLabel}>{t('attHistory')}</Text>
        <Text style={{ color: theme.gold, fontSize: 18 }}>›</Text>
      </TouchableOpacity>

      <Modal visible={histOpen} transparent animationType="slide" onRequestClose={() => setHistOpen(false)}>
        <View style={s.backdrop}>
          <View style={[s.modal, { maxHeight: '80%' }]}>
            <Text style={s.modalTitle}>{t('attHistory')}</Text>
            {history === null ? <ActivityIndicator color={theme.gold} />
              : history.length === 0 ? <Text style={{ color: theme.muted }}>{t('noHistory')}</Text>
              : (
                <ScrollView>
                  {history.map((h, i) => (
                    <View key={h.id || i} style={s.histRow}>
                      <Text style={{ color: theme.text }}>{String(h.date || '').slice(0, 10)}</Text>
                      <View style={{ flexDirection: 'row', gap: 10, alignItems: 'center' }}>
                        {h.status === 'late' ? <Text style={{ color: '#e5484d', fontSize: 12 }}>{t('late')}</Text> : null}
                        <Text style={{ color: theme.sub }}>{h.hours_worked ?? 0} {t('hours')}</Text>
                      </View>
                    </View>
                  ))}
                </ScrollView>
              )}
            <TouchableOpacity style={[s.mBtn, { backgroundColor: theme.chip, marginTop: 10 }]} onPress={() => setHistOpen(false)}>
              <Text style={{ color: theme.chipTxt, fontWeight: 'bold' }}>{t('cancel')}</Text>
            </TouchableOpacity>
          </View>
        </View>
      </Modal>

      <Modal visible={pwOpen} transparent animationType="fade" onRequestClose={() => setPwOpen(false)}>
        <View style={s.backdrop}>
          <View style={s.modal}>
            <Text style={s.modalTitle}>{t('changePassword')}</Text>
            <TextInput style={s.input} placeholder={t('newPassword')} placeholderTextColor={theme.muted}
              secureTextEntry value={pw1} onChangeText={setPw1} />
            <TextInput style={s.input} placeholder={t('confirmPassword')} placeholderTextColor={theme.muted}
              secureTextEntry value={pw2} onChangeText={setPw2} />
            <View style={{ flexDirection: 'row', gap: 10, marginTop: 8 }}>
              <TouchableOpacity style={[s.mBtn, { backgroundColor: theme.chip }]} onPress={() => setPwOpen(false)}>
                <Text style={{ color: theme.chipTxt, fontWeight: 'bold' }}>{t('cancel')}</Text>
              </TouchableOpacity>
              <TouchableOpacity style={[s.mBtn, { backgroundColor: theme.gold }]} onPress={savePassword} disabled={pwBusy}>
                {pwBusy ? <ActivityIndicator color="#0D1126" />
                  : <Text style={{ color: '#0D1126', fontWeight: 'bold' }}>{t('save')}</Text>}
              </TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>
    </ScrollView>
  );
}

function Stat({ label, value, c }) {
  return (
    <View style={{ flexDirection: 'row', justifyContent: 'space-between', backgroundColor: c.card, borderRadius: 10, padding: 16, marginBottom: 8, elevation: 1 }}>
      <Text style={{ color: c.sub }}>{label}</Text>
      <Text style={{ fontSize: 18, fontWeight: 'bold', color: c.text }}>{value}</Text>
    </View>
  );
}
function Center({ children }) { return <View style={{ flex: 1, minHeight: 300, justifyContent: 'center', alignItems: 'center' }}>{children}</View>; }

const styles = (c) => StyleSheet.create({
  avatar: { width: 92, height: 92, borderRadius: 46, backgroundColor: c.gold, justifyContent: 'center', alignItems: 'center', alignSelf: 'center' },
  avatarImg: { width: 92, height: 92, borderRadius: 46, alignSelf: 'center' },
  avatarTxt: { fontSize: 40, color: '#0D1126', fontWeight: 'bold' },
  changePhoto: { color: c.gold, textAlign: 'center', marginTop: 8, fontSize: 13 },
  name: { fontSize: 22, fontWeight: 'bold', textAlign: 'center', marginTop: 10, color: c.text },
  role: { color: c.muted, textAlign: 'center', marginBottom: 20 },
  attBtn: { borderRadius: 12, padding: 16, alignItems: 'center', marginTop: 16 },
  attTxt: { color: '#fff', fontSize: 17, fontWeight: 'bold' },
  section: { color: c.sub, fontSize: 13, fontWeight: 'bold', marginTop: 28, marginBottom: 10 },
  row: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', backgroundColor: c.card, borderRadius: 10, padding: 16, marginBottom: 8 },
  rowLabel: { color: c.text, fontSize: 15 },
  langBtn: { paddingHorizontal: 14, paddingVertical: 6, borderRadius: 8, backgroundColor: c.chip },
  langOn: { backgroundColor: c.gold },
  langTxt: { color: c.chipTxt, fontSize: 13 },
  langTxtOn: { color: '#0D1126', fontWeight: 'bold' },
  backdrop: { flex: 1, backgroundColor: 'rgba(0,0,0,0.55)', justifyContent: 'center', padding: 24 },
  modal: { backgroundColor: c.card, borderRadius: 14, padding: 20 },
  modalTitle: { color: c.text, fontSize: 17, fontWeight: 'bold', marginBottom: 14 },
  input: { backgroundColor: c.bg, color: c.text, borderRadius: 10, padding: 12, marginBottom: 10, borderWidth: 1, borderColor: c.border },
  mBtn: { flex: 1, borderRadius: 10, padding: 14, alignItems: 'center' },
  histRow: { flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 12, borderBottomWidth: 1, borderBottomColor: c.border },
});
