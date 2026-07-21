import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:supabase_flutter/supabase_flutter.dart';
import 'package:dio/dio.dart';
import 'core/auth/auth_provider.dart';
import 'core/theme/app_theme.dart';
import 'features/auth/screens/login_screen.dart';
import 'features/agent/screens/lead_detail_screen.dart';
import 'features/gamification/screens/leaderboard_screen.dart';
import 'features/gamification/screens/quests_screen.dart';
import 'features/gamification/screens/store_screen.dart';
import 'features/admin/screens/employees_screen.dart';
import 'features/admin/screens/competitions_screen.dart';
import 'features/agent/screens/activity_feed_screen.dart';
import 'features/agent/screens/attendance_screen.dart';
import 'features/agent/screens/documents_screen.dart';
import 'features/agent/screens/listings_screen.dart';
import 'features/gamification/screens/skills_screen.dart';
import 'features/gamification/screens/map_screen.dart';
import 'features/gamification/screens/seasons_screen.dart';
import 'features/admin/screens/reports_screen.dart';
import 'shell/app_shell.dart';

const _backendUrl = 'https://al-saeb-crm.online';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();

  // Fetch Supabase config from backend (same as web frontend's /api/config)
  final dio = Dio();
  final configResp = await dio.get('$_backendUrl/api/config');
  final config = configResp.data as Map<String, dynamic>;

  await Supabase.initialize(
    url: config['supabase_url'],
    anonKey: config['supabase_anon_key'],
  );

  runApp(const AlSaebApp());
}

class AlSaebApp extends StatelessWidget {
  const AlSaebApp({super.key});

  @override
  Widget build(BuildContext context) {
    return ChangeNotifierProvider(
      create: (_) => AuthProvider()..checkAuth(),
      child: MaterialApp(
        title: 'AlSaeb CRM',
        debugShowCheckedModeBanner: false,
        theme: AppTheme.darkTheme,
        home: const _AuthGate(),
        routes: {
          '/login': (_) => const LoginScreen(),
          '/home': (_) => const AppShell(),
          '/lead-detail': (_) => const LeadDetailScreen(),
          '/leaderboard': (_) => const LeaderboardScreen(),
          '/quests': (_) => const QuestsScreen(),
          '/store': (_) => const StoreScreen(),
          '/admin/employees': (_) => const EmployeesScreen(),
          '/admin/competitions': (_) => const CompetitionsScreen(),
          '/admin/reports': (_) => const ReportsScreen(),
          '/feed': (_) => const ActivityFeedScreen(),
          '/attendance': (_) => const AttendanceScreen(),
          '/documents': (_) => const DocumentsScreen(),
          '/listings': (_) => const ListingsScreen(),
          '/skills': (_) => const SkillsScreen(),
          '/map': (_) => const MapScreen(),
          '/seasons': (_) => const SeasonsScreen(),
        },
      ),
    );
  }
}

class _AuthGate extends StatelessWidget {
  const _AuthGate();

  @override
  Widget build(BuildContext context) {
    final auth = context.watch<AuthProvider>();

    // Still initializing
    if (!auth.initialized) {
      return const Scaffold(
        body: Center(child: CircularProgressIndicator()),
      );
    }

    return auth.isLoggedIn ? const AppShell() : const LoginScreen();
  }
}
