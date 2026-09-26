import { useState, useEffect } from 'react';
import { View, Text, TextInput, TouchableOpacity, ScrollView, ActivityIndicator, Linking, StyleSheet, Alert, Modal } from 'react-native';
import { useLocalSearchParams } from 'expo-router';
import { Api, LEAD_STATUS_KEYS } from '../../lib/api';
import { usePrefs } from '../../lib/prefs';
import { fmtDate } from '../../components/LeadsScreen';

export default function LeadDetail() {
  const { theme, t } = usePrefs();
  const s = styles(theme);
  const p = useLocalSearchParams();
  const { id, source } = p;

  const [status, setStatus] = useState(p.status || 'new');
  const [lead, setLead] = useState({ name: p.name || '', phone: p.phone || '', email: '', budget: '', preferred_location: '', property_type: '' });
  const [notes, setNotes] = useState(null);
  const [noteText, setNoteText] = useState('');
  const [saving, setSaving] = useState(false);
  const [editOpen, setEditOpen] = useState(false);
  const [draft, setDraft] = useState(lead);
  const [editBusy, setEditBusy] = useState(false);
  const [trOpen, setTrOpen] = useState(false);
  const [colleagues, setColleagues] = useState(null);
  const [trBusy, setTrBusy] = useState(false);

  const digits = (x) => String(x || '').replace(/[^0-9]/g, '');

  useEffect(() => { loadNotes(); }, []);
  async function loadNotes() {
    try { setNotes(await Api.notes(id)); } catch { setNotes([]); }
  }

  // ⚠️ كانت `Api.logCall(id)` من غير نتيجة — والدالة بتحط
  // outcome:'answered' مثبّتة. يعني كل مكالمة كانت بتتسجّل «ردّ»
  // حتى لو محدش ردّ. بيانات غلط أوحش من بيانات ناقصة: الناقصة
  // بتبان، والغلط بيتصدّق ويتبني عليه.
  async function call() {
    const ph = digits(lead.phone); if (!ph) return;
    // ⚠️ الـ+ صراحةً: `digits()` بيشيله، فـ`tel:971...` الأندرويد
    // بيتصل بيه محلّي/غلط (زي ما ظهر لحسين)، والآيفون بيتصرّف لوحده.
    // `tel:+971...` بيخلّي الاتنين يتصلوا دولي صح، زي بعض بالظبط.
    // (واتساب فوق بيفضل من غير + — wa.me بيطلب أرقام بس.)
    Linking.openURL(`tel:+${ph}`);
    setTimeout(askOutcome, 800);
  }

  function askOutcome() {
    Alert.alert(
      t('callResult') || 'نتيجة المكالمة؟',
      lead.name || '',
      [
        { text: 'ردّ', onPress: () => saveOutcome('answered') },
        { text: 'مردّش', onPress: () => saveOutcome('no_answer') },
        { text: 'يتصل تاني', onPress: () => saveOutcome('callback') },
        { text: 'مش دلوقتي', style: 'cancel' },
      ],
      { cancelable: true },
    );
  }

  async function saveOutcome(outcome) {
    try { await Api.logCall(id, outcome); }
    catch (e) { Alert.alert(t('error'), String(e.message || e)); }
  }
  async function whatsapp() {
    const ph = digits(lead.phone); if (!ph) return;
    Linking.openURL(`https://wa.me/${ph}`);
    try { await Api.logWhatsapp(id); } catch {}
  }
  async function meeting() {
    try { await Api.logMeeting(id); Alert.alert(t('done'), t('meetingLogged')); }
    catch (e) { Alert.alert(t('error'), String(e.message || e)); }
  }
  async function changeStatus(k) {
    const prev = status;
    setStatus(k);
    try { await Api.setStatus(id, k); }
    catch (e) { setStatus(prev); Alert.alert(t('error'), String(e.message || e)); }
  }
  async function addNote() {
    const txt = noteText.trim(); if (!txt) return;
    setSaving(true);
    try { await Api.addNote(id, txt); setNoteText(''); await loadNotes(); }
    catch (e) { Alert.alert(t('error'), String(e.message || e)); }
    finally { setSaving(false); }
  }
  function openEdit() { setDraft({ ...lead }); setEditOpen(true); }

  async function openTransfer() {
    setTrOpen(true);
    if (colleagues === null) {
      try { setColleagues(await Api.employees()); } catch { setColleagues([]); }
    }
  }
  async function doTransfer(empId) {
    setTrBusy(true);
    try {
      await Api.transferLead(id, empId);
      setTrOpen(false);
      Alert.alert(t('done'), t('transferred'));
    } catch (e) { Alert.alert(t('error'), String(e.message || e)); }
    finally { setTrBusy(false); }
  }
  async function saveEdit() {
    const body = {};
    ['name', 'phone', 'email', 'budget', 'preferred_location', 'property_type'].forEach((k) => {
      const v = (draft[k] ?? '').toString().trim();
      if (v !== (lead[k] ?? '')) body[k] = v;
    });
    if (!Object.keys(body).length) return setEditOpen(false);
    setEditBusy(true);
    try {
      await Api.updateLead(id, body);
      setLead((x) => ({ ...x, ...body }));
      setEditOpen(false);
      Alert.alert(t('done'), t('leadUpdated'));
    } catch (e) { Alert.alert(t('error'), String(e.message || e)); }
    finally { setEditBusy(false); }
  }

  const F = ({ k, label }) => (
    <View style={{ marginBottom: 10 }}>
      <Text style={{ color: theme.sub, marginBottom: 6, fontSize: 13 }}>{label}</Text>
      <TextInput
        style={s.input}
        value={String(draft[k] ?? '')}
        onChangeText={(v) => setDraft((d) => ({ ...d, [k]: v }))}
        placeholderTextColor={theme.muted}
      />
    </View>
  );

  return (
    <ScrollView contentContainerStyle={{ padding: 16 }}>
      <Text style={s.name}>{lead.name || '—'}</Text>
      <View style={{ flexDirection: 'row', gap: 8, marginTop: 8 }}>
        <TouchableOpacity style={s.editBtn} onPress={openEdit}>
          <Text style={s.editTxt}>✎ {t('editLead')}</Text>
        </TouchableOpacity>
        <TouchableOpacity style={s.editBtn} onPress={openTransfer}>
          <Text style={s.editTxt}>↪ {t('transfer')}</Text>
        </TouchableOpacity>
      </View>
      {lead.phone ? <Text style={s.meta}>{lead.phone}</Text> : null}
      {lead.email ? <Text style={s.meta}>{lead.email}</Text> : null}
      {source ? <Text style={s.meta}>{source}</Text> : null}

      <View style={s.row}>
        <TouchableOpacity style={[s.action, { backgroundColor: '#22a745' }]} onPress={call}>
          <Text style={s.actionTxt}>📞</Text>
        </TouchableOpacity>
        <TouchableOpacity style={[s.action, { backgroundColor: '#25D366' }]} onPress={whatsapp}>
          <Text style={s.actionTxt}>💬</Text>
        </TouchableOpacity>
        <TouchableOpacity style={[s.action, { backgroundColor: '#4267B2' }]} onPress={meeting}>
          <Text style={s.actionTxt}>🤝</Text>
        </TouchableOpacity>
      </View>

      <Text style={[s.section, { color: theme.text }]}>{t('leadDetails')}</Text>
      <View style={s.statusWrap}>
        {LEAD_STATUS_KEYS.map((k) => (
          <TouchableOpacity key={k}
            style={[s.statusChip, status === k && s.statusActive]}
            onPress={() => changeStatus(k)}>
            <Text style={[s.statusTxt, status === k && { color: '#0D1126', fontWeight: 'bold' }]}>{t('st_' + k)}</Text>
          </TouchableOpacity>
        ))}
      </View>

      <Text style={[s.section, { color: theme.gold }]}>📝</Text>
      <View style={s.noteRow}>
        <TextInput style={s.noteInput} value={noteText} onChangeText={setNoteText}
          placeholderTextColor={theme.muted} multiline />
        <TouchableOpacity style={s.sendBtn} onPress={addNote} disabled={saving}>
          {saving ? <ActivityIndicator color="#0D1126" /> : <Text style={{ color: '#0D1126', fontSize: 18 }}>↑</Text>}
        </TouchableOpacity>
      </View>

      {notes === null ? <ActivityIndicator style={{ marginTop: 16 }} color={theme.gold} />
        : notes.length === 0 ? <Text style={{ color: theme.muted, marginTop: 12 }}>—</Text>
        : notes.map((n, i) => {
            const txt = typeof n === 'object' ? (n.note_text || n.note || n.text || '') : String(n);
            const when = typeof n === 'object' ? (n.created_at || '') : '';
            const author = typeof n === 'object' ? (n.employees?.full_name || n.author_name || n.created_by_name || '') : '';
            return (
              <View key={i} style={s.noteCard}>
                <Text style={{ color: theme.text }}>{txt}</Text>
                <View style={{ flexDirection: 'row', justifyContent: 'space-between', marginTop: 4 }}>
                  {author ? <Text style={s.noteAuthor}>✍️ {author}</Text> : <View />}
                  {when ? <Text style={s.noteDate}>{fmtDate(when)}</Text> : null}
                </View>
              </View>
            );
          })}

      <Modal visible={trOpen} transparent animationType="fade" onRequestClose={() => setTrOpen(false)}>
        <View style={s.backdrop}>
          <View style={{ flex: 1, justifyContent: 'center', padding: 20 }}>
            <View style={[s.modal, { maxHeight: '75%' }]}>
              <Text style={s.modalTitle}>{t('pickColleague')}</Text>
              {colleagues === null ? <ActivityIndicator color={theme.gold} />
                : (
                  <ScrollView>
                    {colleagues.map((c) => (
                      <TouchableOpacity key={c.id} style={s.colRow}
                        onPress={() => doTransfer(c.id)} disabled={trBusy}>
                        <Text style={{ color: theme.text, fontSize: 15 }}>{c.full_name || '—'}</Text>
                        <Text style={{ color: theme.muted, fontSize: 12 }}>{c.role || ''}</Text>
                      </TouchableOpacity>
                    ))}
                  </ScrollView>
                )}
              <TouchableOpacity style={[s.mBtn, { backgroundColor: theme.chip, marginTop: 10 }]} onPress={() => setTrOpen(false)}>
                <Text style={{ color: theme.chipTxt, fontWeight: 'bold' }}>{t('cancel')}</Text>
              </TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>

      <Modal visible={editOpen} transparent animationType="fade" onRequestClose={() => setEditOpen(false)}>
        <View style={s.backdrop}>
          <ScrollView contentContainerStyle={{ flexGrow: 1, justifyContent: 'center', padding: 20 }}>
            <View style={s.modal}>
              <Text style={s.modalTitle}>{t('editLead')}</Text>
              <F k="name" label={t('fName')} />
              <F k="phone" label={t('fPhone')} />
              <F k="email" label={t('fEmail')} />
              <F k="budget" label={t('fBudget')} />
              <F k="preferred_location" label={t('fLocation')} />
              <F k="property_type" label={t('fType')} />
              <View style={{ flexDirection: 'row', gap: 10, marginTop: 8 }}>
                <TouchableOpacity style={[s.mBtn, { backgroundColor: theme.chip }]} onPress={() => setEditOpen(false)}>
                  <Text style={{ color: theme.chipTxt, fontWeight: 'bold' }}>{t('cancel')}</Text>
                </TouchableOpacity>
                <TouchableOpacity style={[s.mBtn, { backgroundColor: theme.gold }]} onPress={saveEdit} disabled={editBusy}>
                  {editBusy ? <ActivityIndicator color="#0D1126" />
                    : <Text style={{ color: '#0D1126', fontWeight: 'bold' }}>{t('save')}</Text>}
                </TouchableOpacity>
              </View>
            </View>
          </ScrollView>
        </View>
      </Modal>
    </ScrollView>
  );
}

const styles = (c) => StyleSheet.create({
  name: { fontSize: 24, fontWeight: 'bold', color: c.text, flex: 1 },
  editBtn: { backgroundColor: c.chip, paddingHorizontal: 12, paddingVertical: 7, borderRadius: 8 },
  editTxt: { color: c.chipTxt, fontSize: 12, fontWeight: 'bold' },
  meta: { color: c.sub, fontSize: 15, marginTop: 2 },
  row: { flexDirection: 'row', gap: 12, marginTop: 20 },
  action: { flex: 1, padding: 14, borderRadius: 10, alignItems: 'center' },
  actionTxt: { color: '#fff', fontSize: 18, fontWeight: 'bold' },
  section: { fontWeight: 'bold', fontSize: 16, marginTop: 24, marginBottom: 8 },
  statusWrap: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  statusChip: { borderWidth: 1, borderColor: c.border, borderRadius: 20, paddingHorizontal: 14, paddingVertical: 7, backgroundColor: c.card },
  statusActive: { backgroundColor: c.gold, borderColor: c.gold },
  statusTxt: { color: c.sub },
  noteRow: { flexDirection: 'row', gap: 8, alignItems: 'flex-end' },
  noteInput: { flex: 1, backgroundColor: c.card, color: c.text, borderWidth: 1, borderColor: c.border, borderRadius: 8, padding: 12, minHeight: 48 },
  sendBtn: { backgroundColor: c.gold, width: 48, height: 48, borderRadius: 10, justifyContent: 'center', alignItems: 'center' },
  noteCard: { backgroundColor: c.card, borderRadius: 8, padding: 12, marginTop: 8, elevation: 1 },
  noteDate: { fontSize: 12, color: c.muted },
  noteAuthor: { fontSize: 12, color: c.gold, fontWeight: 'bold' },
  backdrop: { flex: 1, backgroundColor: 'rgba(0,0,0,0.55)' },
  modal: { backgroundColor: c.card, borderRadius: 14, padding: 20 },
  modalTitle: { color: c.text, fontSize: 17, fontWeight: 'bold', marginBottom: 14 },
  input: { backgroundColor: c.bg, color: c.text, borderRadius: 10, padding: 12, borderWidth: 1, borderColor: c.border },
  mBtn: { flex: 1, borderRadius: 10, padding: 14, alignItems: 'center' },
  colRow: { paddingVertical: 14, borderBottomWidth: 1, borderBottomColor: c.border },
});
