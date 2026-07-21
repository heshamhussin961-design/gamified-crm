import { useState } from 'react';
import { View, Text, TouchableOpacity, StyleSheet, StatusBar } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Session } from '../lib/session';
import { COLORS } from '../lib/api';
import LeadsScreen from '../components/LeadsScreen';
import ProjectsScreen from '../components/ProjectsScreen';
import TasksScreen from '../components/TasksScreen';
import PartnershipsScreen from '../components/PartnershipsScreen';
import ProfileScreen from '../components/ProfileScreen';

const TABS = [
  { key: 'leads', label: 'العملاء', icon: '👥' },
  { key: 'projects', label: 'المشاريع', icon: '🏢' },
  { key: 'tasks', label: 'المهام', icon: '🚩' },
  { key: 'partners', label: 'الشراكات', icon: '🤝' },
  { key: 'profile', label: 'حسابي', icon: '👤' },
];

export default function Home() {
  const router = useRouter();
  const [tab, setTab] = useState('leads');
  const [reloadSignal, setReloadSignal] = useState(0);

  async function logout() {
    await Session.logout();
    router.replace('/');
  }

  const current = TABS.find((t) => t.key === tab);

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: COLORS.bg }} edges={['top']}>
      <StatusBar barStyle="light-content" backgroundColor={COLORS.navy} />
      <View style={s.header}>
        <Text style={s.headerTitle}>{current.label}</Text>
        <View style={{ flexDirection: 'row', gap: 16 }}>
          <TouchableOpacity onPress={() => router.push('/notifications')}><Text style={s.icon}>🔔</Text></TouchableOpacity>
          <TouchableOpacity onPress={logout}><Text style={s.icon}>⎋</Text></TouchableOpacity>
        </View>
      </View>

      <View style={{ flex: 1 }}>
        {tab === 'leads' && <LeadsScreen reloadSignal={reloadSignal} />}
        {tab === 'projects' && <ProjectsScreen />}
        {tab === 'tasks' && <TasksScreen />}
        {tab === 'partners' && <PartnershipsScreen />}
        {tab === 'profile' && <ProfileScreen />}
      </View>

      {tab === 'leads' && (
        <TouchableOpacity style={s.fab} onPress={async () => {
          router.push('/add-lead');
          setReloadSignal((x) => x + 1);
        }}>
          <Text style={s.fabTxt}>＋ عميل جديد</Text>
        </TouchableOpacity>
      )}

      <View style={s.tabbar}>
        {TABS.map((t) => (
          <TouchableOpacity key={t.key} style={s.tab} onPress={() => setTab(t.key)}>
            <Text style={[s.tabIcon, tab === t.key && { opacity: 1 }]}>{t.icon}</Text>
            <Text style={[s.tabLabel, tab === t.key && { color: COLORS.gold, fontWeight: 'bold' }]}>{t.label}</Text>
          </TouchableOpacity>
        ))}
      </View>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  header: { backgroundColor: COLORS.navy, flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', padding: 16 },
  headerTitle: { color: '#fff', fontSize: 18, fontWeight: 'bold' },
  icon: { color: '#fff', fontSize: 20 },
  fab: { position: 'absolute', bottom: 82, left: 16, backgroundColor: COLORS.gold, paddingHorizontal: 20, paddingVertical: 14, borderRadius: 28, elevation: 4 },
  fabTxt: { color: COLORS.navy, fontWeight: 'bold', fontSize: 15 },
  tabbar: { flexDirection: 'row', backgroundColor: '#fff', borderTopWidth: 1, borderTopColor: '#eee', paddingBottom: 6, paddingTop: 6 },
  tab: { flex: 1, alignItems: 'center' },
  tabIcon: { fontSize: 20, opacity: 0.5 },
  tabLabel: { fontSize: 11, color: '#888', marginTop: 2 },
});
