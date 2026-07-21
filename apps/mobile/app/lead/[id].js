import { useState, useEffect } from 'react';
import { View, Text, TextInput, TouchableOpacity, ScrollView, ActivityIndicator, Linking, StyleSheet, Alert } from 'react-native';
import { useLocalSearchParams } from 'expo-router';
import { Api, LEAD_STATUSES, COLORS } from '../../lib/api';
import { fmtDate } from '../../components/LeadsScreen';

export default function LeadDetail() {
  const { id, name, phone, source } = useLocalSearchParams();
  const [status, setStatus] = useState(useLocalSearchParams().status || 'new');
  const [notes, setNotes] = useState(null);
  const [noteText, setNoteText] = useState('');
  const [saving, setSaving] = useState(false);

  const digits = (p) => String(p || '').replace(/[^0-9]/g, '');

  useEffect(() => { loadNotes(); }, []);
  async function loadNotes() {
    try { setNotes(await Api.notes(id)); } catch { setNotes([]); }
  }

  async function call() {
    const ph = digits(phone); if (!ph) return;
    Linking.openURL(`tel:${ph}`);
    try { await Api.logCall(id); } catch {}
  }
  async function whatsapp() {
    const ph = digits(phone); if (!ph) return;
    Linking.openURL(`https://wa.me/${ph}`);
    try { await Api.logWhatsapp(id); } catch {}
  }
  async function changeStatus(k) {
    setStatus(k);
    try { await Api.setStatus(id, k); Alert.alert('تم', 'تم تحديث الحالة ✅'); }
    catch (e) { Alert.alert('خطأ', String(e.message || e)); }
  }
  async function addNote() {
    const t = noteText.trim(); if (!t) return;
    setSaving(true);
    try { await Api.addNote(id, t); setNoteText(''); await loadNotes(); }
    catch (e) { Alert.alert('خطأ', String(e.message || e)); }
    finally { setSaving(false); }
  }

  return (
    <ScrollView contentContainerStyle={{ padding: 16 }}>
      <Text style={s.name}>{name || '—'}</Text>
      {phone ? <Text style={s.meta}>{phone}</Text> : null}
      {source ? <Text style={s.meta}>المصدر: {source}</Text> : null}

      <View style={s.row}>
        <TouchableOpacity style={[s.action, { backgroundColor: '#22a745' }]} onPress={call}>
          <Text style={s.actionTxt}>📞 اتصال</Text>
        </TouchableOpacity>
        <TouchableOpacity style={[s.action, { backgroundColor: '#25D366' }]} onPress={whatsapp}>
          <Text style={s.actionTxt}>💬 واتساب</Text>
        </TouchableOpacity>
      </View>

      <Text style={s.section}>الحالة</Text>
      <View style={s.statusWrap}>
        {Object.entries(LEAD_STATUSES).map(([k, v]) => (
          <TouchableOpacity key={k}
            style={[s.statusChip, status === k && s.statusActive]}
            onPress={() => changeStatus(k)}>
            <Text style={[s.statusTxt, status === k && { color: COLORS.navy, fontWeight: 'bold' }]}>{v}</Text>
          </TouchableOpacity>
        ))}
      </View>

      <Text style={[s.section, { color: COLORS.gold }]}>الملاحظات</Text>
      <View style={s.noteRow}>
        <TextInput style={s.noteInput} placeholder="اكتب ملاحظة..." value={noteText} onChangeText={setNoteText} multiline />
        <TouchableOpacity style={s.sendBtn} onPress={addNote} disabled={saving}>
          {saving ? <ActivityIndicator color="#fff" /> : <Text style={{ color: '#fff', fontSize: 18 }}>↑</Text>}
        </TouchableOpacity>
      </View>

      {notes === null ? <ActivityIndicator style={{ marginTop: 16 }} color={COLORS.gold} />
        : notes.length === 0 ? <Text style={{ color: '#999', marginTop: 12 }}>لا توجد ملاحظات بعد</Text>
        : notes.map((n, i) => {
            const txt = typeof n === 'object' ? (n.note || n.text || '') : String(n);
            const when = typeof n === 'object' ? (n.created_at || '') : '';
            return (
              <View key={i} style={s.noteCard}>
                <Text>{txt}</Text>
                {when ? <Text style={s.noteDate}>{fmtDate(when)}</Text> : null}
              </View>
            );
          })}
    </ScrollView>
  );
}

const s = StyleSheet.create({
  name: { fontSize: 24, fontWeight: 'bold', color: '#111' },
  meta: { color: '#666', fontSize: 15 },
  row: { flexDirection: 'row', gap: 12, marginTop: 20 },
  action: { flex: 1, padding: 14, borderRadius: 10, alignItems: 'center' },
  actionTxt: { color: '#fff', fontSize: 16, fontWeight: 'bold' },
  section: { fontWeight: 'bold', fontSize: 16, marginTop: 24, marginBottom: 8 },
  statusWrap: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  statusChip: { borderWidth: 1, borderColor: '#ccc', borderRadius: 20, paddingHorizontal: 14, paddingVertical: 7 },
  statusActive: { backgroundColor: COLORS.gold, borderColor: COLORS.gold },
  statusTxt: { color: '#444' },
  noteRow: { flexDirection: 'row', gap: 8, alignItems: 'flex-end' },
  noteInput: { flex: 1, backgroundColor: '#fff', borderWidth: 1, borderColor: '#ddd', borderRadius: 8, padding: 12, textAlign: 'right' },
  sendBtn: { backgroundColor: COLORS.gold, width: 48, height: 48, borderRadius: 10, justifyContent: 'center', alignItems: 'center' },
  noteCard: { backgroundColor: '#fff', borderRadius: 8, padding: 12, marginTop: 8, elevation: 1 },
  noteDate: { fontSize: 12, color: '#999', marginTop: 4 },
});
