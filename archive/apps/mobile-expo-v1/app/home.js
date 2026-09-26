import { useState, useEffect } from 'react';
import { View, Text, TouchableOpacity, StyleSheet, StatusBar } from 'react-native';
import { SafeAreaView, useSafeAreaInsets } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Session } from '../lib/session';
import { usePrefs } from '../lib/prefs';
import { registerForPush } from '../lib/push';
import LeadsScreen from '../components/LeadsScreen';
import ProjectsScreen from '../components/ProjectsScreen';
import TasksScreen from '../components/TasksScreen';
import PartnershipsScreen from '../components/PartnershipsScreen';
import ProfileScreen from '../components/ProfileScreen';
import RewardsScreen from '../components/RewardsScreen';

const TABS = [
  { key: 'leads', tkey: 'leads', icon: '👥' },
  { key: 'projects', tkey: 'projects', icon: '🏢' },
  { key: 'tasks', tkey: 'tasks', icon: '🚩' },
  { key: 'partners', tkey: 'partners', icon: '🤝' },
  { key: 'rewards', tkey: 'rewards', icon: '🏆' },
  { key: 'profile', tkey: 'profile', icon: '👤' },
];

export default function Home() {
  const router = useRouter();
  const { theme, t } = usePrefs();
  const insets = useSafeAreaInsets();
  const bottomPad = Math.max(insets.bottom, 8);
  const [tab, setTab] = useState('leads');
  const [reloadSignal, setReloadSignal] = useState(0);

  // تسجيل الجهاز للإشعارات الفورية عند الدخول
  useEffect(() => { registerForPush(); }, []);

  async function logout() {
    await Session.logout();
    router.replace('/');
  }

  const current = TABS.find((x) => x.key === tab);
  const s = styles(theme);

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: theme.bg }} edges={['top']}>
      <StatusBar barStyle="light-content" backgroundColor={theme.headerBg} />
      <View style={s.header}>
        <Text style={s.headerTitle}>{t(current.tkey)}</Text>
        <View style={{ flexDirection: 'row', gap: 16 }}>
          <TouchableOpacity onPress={() => router.push('/chat')}><Text style={s.icon}>💬</Text></TouchableOpacity>
          <TouchableOpacity onPress={() => router.push('/notifications')}><Text style={s.icon}>🔔</Text></TouchableOpacity>
          <TouchableOpacity onPress={logout}><Text style={s.icon}>⎋</Text></TouchableOpacity>
        </View>
      </View>

      <View style={{ flex: 1 }}>
        {tab === 'leads' && <LeadsScreen reloadSignal={reloadSignal} />}
        {tab === 'projects' && <ProjectsScreen />}
        {tab === 'tasks' && <TasksScreen />}
        {tab === 'partners' && <PartnershipsScreen />}
        {tab === 'rewards' && <RewardsScreen />}
        {tab === 'profile' && <ProfileScreen />}
      </View>

      {tab === 'leads' && (
        <TouchableOpacity style={[s.fab, { bottom: 76 + bottomPad }]} onPress={async () => {
          router.push('/add-lead');
          setReloadSignal((x) => x + 1);
        }}>
          <Text style={s.fabTxt}>{t('newLead')}</Text>
        </TouchableOpacity>
      )}

      <View style={[s.tabbar, { paddingBottom: bottomPad }]}>
        {TABS.map((x) => (
          <TouchableOpacity key={x.key} style={s.tab} onPress={() => setTab(x.key)}>
            <Text style={[s.tabIcon, tab === x.key && { opacity: 1 }]}>{x.icon}</Text>
            <Text style={[s.tabLabel, tab === x.key && { color: theme.gold, fontWeight: 'bold' }]}>{t(x.tkey)}</Text>
          </TouchableOpacity>
        ))}
      </View>
    </SafeAreaView>
  );
}

const styles = (c) => StyleSheet.create({
  header: { backgroundColor: c.headerBg, flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', padding: 16 },
  headerTitle: { color: c.headerTxt, fontSize: 18, fontWeight: 'bold' },
  icon: { color: c.headerTxt, fontSize: 20 },
  fab: { position: 'absolute', insetInlineStart: 16, backgroundColor: c.gold, paddingHorizontal: 20, paddingVertical: 14, borderRadius: 28, elevation: 4 },
  fabTxt: { color: '#0D1126', fontWeight: 'bold', fontSize: 15 },
  tabbar: { flexDirection: 'row', backgroundColor: c.tabbar, borderTopWidth: 1, borderTopColor: c.border, paddingBottom: 6, paddingTop: 6 },
  tab: { flex: 1, alignItems: 'center' },
  tabIcon: { fontSize: 20, opacity: 0.5 },
  tabLabel: { fontSize: 11, color: c.muted, marginTop: 2 },
});
