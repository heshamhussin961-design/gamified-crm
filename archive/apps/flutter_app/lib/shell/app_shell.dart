import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../core/auth/auth_provider.dart';
import '../core/theme/app_theme.dart';
import '../core/widgets/xp_bar.dart';
import '../features/agent/screens/leads_screen.dart';
import '../features/gamification/screens/profile_screen.dart';
import '../features/gamification/screens/leaderboard_screen.dart';
import '../features/admin/screens/admin_dashboard_screen.dart';
import '../features/admin/screens/employees_screen.dart';

class AppShell extends StatefulWidget {
  const AppShell({super.key});

  @override
  State<AppShell> createState() => _AppShellState();
}

class _AppShellState extends State<AppShell> {
  int _currentIndex = 0;

  @override
  Widget build(BuildContext context) {
    final auth = context.watch<AuthProvider>();
    final isAdmin = auth.isAdmin;

    final pages = isAdmin
        ? const [AdminDashboardScreen(), EmployeesScreen(), LeadsScreen(), LeaderboardScreen(), ProfileScreen()]
        : const [LeadsScreen(), LeaderboardScreen(), ProfileScreen()];

    final navItems = isAdmin
        ? const [
            BottomNavigationBarItem(icon: Icon(Icons.dashboard), label: 'لوحة التحكم'),
            BottomNavigationBarItem(icon: Icon(Icons.people), label: 'الموظفين'),
            BottomNavigationBarItem(icon: Icon(Icons.contacts), label: 'العملاء'),
            BottomNavigationBarItem(icon: Icon(Icons.leaderboard), label: 'المتصدرين'),
            BottomNavigationBarItem(icon: Icon(Icons.person), label: 'حسابي'),
          ]
        : const [
            BottomNavigationBarItem(icon: Icon(Icons.contacts), label: 'العملاء'),
            BottomNavigationBarItem(icon: Icon(Icons.leaderboard), label: 'المتصدرين'),
            BottomNavigationBarItem(icon: Icon(Icons.person), label: 'حسابي'),
          ];

    return Scaffold(
      body: IndexedStack(
        index: _currentIndex,
        children: pages,
      ),
      bottomNavigationBar: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          // XP bar above nav
          if (auth.isLoggedIn)
            Container(
              color: AppTheme.bgCard,
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 6),
              child: XpBar(currentXp: auth.totalXp, level: auth.level, title: auth.title, showLabel: false),
            ),
          BottomNavigationBar(
            currentIndex: _currentIndex,
            onTap: (i) => setState(() => _currentIndex = i),
            items: navItems,
          ),
        ],
      ),
    );
  }
}
