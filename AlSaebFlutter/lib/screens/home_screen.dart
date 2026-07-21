import 'package:flutter/material.dart';
import '../session.dart';
import 'leads_screen.dart';
import 'projects_screen.dart';
import 'tasks_screen.dart';
import 'partnerships_screen.dart';
import 'profile_screen.dart';
import 'notifications_screen.dart';
import 'add_lead_screen.dart';
import 'login_screen.dart';

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key});
  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  int _index = 0;
  final _leadsKey = GlobalKey<LeadsScreenState>();

  late final List<Widget> _pages = [
    LeadsScreen(key: _leadsKey),
    const ProjectsScreen(),
    const TasksScreen(),
    const PartnershipsScreen(),
    const ProfileScreen(),
  ];
  final _titles = const ['العملاء', 'المشاريع', 'المهام', 'الشراكات', 'حسابي'];

  Future<void> _logout() async {
    await Session.logout();
    if (!mounted) return;
    Navigator.pushReplacement(
        context, MaterialPageRoute(builder: (_) => const LoginScreen()));
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Text(_titles[_index]),
        actions: [
          IconButton(
            onPressed: () => Navigator.push(context,
                MaterialPageRoute(builder: (_) => const NotificationsScreen())),
            icon: const Icon(Icons.notifications_outlined),
          ),
          IconButton(onPressed: _logout, icon: const Icon(Icons.logout)),
        ],
      ),
      body: IndexedStack(index: _index, children: _pages),
      floatingActionButton: _index == 0
          ? FloatingActionButton.extended(
              onPressed: () async {
                final added = await Navigator.push(context,
                    MaterialPageRoute(builder: (_) => const AddLeadScreen()));
                if (added == true) _leadsKey.currentState?.reload();
              },
              backgroundColor: const Color(0xFFD4AF37),
              foregroundColor: const Color(0xFF0D1126),
              icon: const Icon(Icons.add),
              label: const Text('عميل جديد'),
            )
          : null,
      bottomNavigationBar: NavigationBar(
        selectedIndex: _index,
        onDestinationSelected: (i) => setState(() => _index = i),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.people_outline), selectedIcon: Icon(Icons.people), label: 'العملاء'),
          NavigationDestination(icon: Icon(Icons.apartment_outlined), selectedIcon: Icon(Icons.apartment), label: 'المشاريع'),
          NavigationDestination(icon: Icon(Icons.flag_outlined), selectedIcon: Icon(Icons.flag), label: 'المهام'),
          NavigationDestination(icon: Icon(Icons.handshake_outlined), selectedIcon: Icon(Icons.handshake), label: 'الشراكات'),
          NavigationDestination(icon: Icon(Icons.person_outline), selectedIcon: Icon(Icons.person), label: 'حسابي'),
        ],
      ),
    );
  }
}
