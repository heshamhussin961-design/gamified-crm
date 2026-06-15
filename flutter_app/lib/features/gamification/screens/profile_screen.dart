import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../../../core/api/api_client.dart';
import '../../../core/auth/auth_provider.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/xp_bar.dart';
import 'edit_profile_screen.dart';
import 'stamina_break_room_screen.dart';
import 'squads_screen.dart';
import 'skills_screen.dart';
import 'map_screen.dart';
import 'seasons_screen.dart';
import '../../agent/screens/activity_feed_screen.dart';
import '../../agent/screens/attendance_screen.dart';
import '../../agent/screens/documents_screen.dart';
import '../../agent/screens/listings_screen.dart';

class ProfileScreen extends StatefulWidget {
  const ProfileScreen({super.key});

  @override
  State<ProfileScreen> createState() => _ProfileScreenState();
}

class _ProfileScreenState extends State<ProfileScreen> {
  final _api = ApiClient();
  List<dynamic> _badges = [];
  bool _loadingBadges = true;

  @override
  void initState() {
    super.initState();
    _loadBadges();
  }

  Future<void> _loadBadges() async {
    try {
      final resp = await _api.getBadges();
      setState(() {
        _badges = resp['data'] ?? [];
        _loadingBadges = false;
      });
    } catch (_) {
      setState(() => _loadingBadges = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final auth = context.watch<AuthProvider>();

    return Scaffold(
      appBar: AppBar(
        title: const Text('حسابي'),
        actions: [
          IconButton(
            icon: const Icon(Icons.logout, color: AppTheme.danger),
            onPressed: () async {
              await auth.logout();
              if (context.mounted) Navigator.pushReplacementNamed(context, '/login');
            },
          ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: () async {
          await auth.refreshProfile();
          await _loadBadges();
        },
        child: SingleChildScrollView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: const EdgeInsets.all(16),
          child: Column(
            children: [
              // Avatar + Name
              CircleAvatar(
                radius: 40,
                backgroundColor: AppTheme.primary,
                backgroundImage: auth.avatarUrl != null ? NetworkImage(auth.avatarUrl!) : null,
                child: auth.avatarUrl == null
                    ? Text(auth.fullName.isNotEmpty ? auth.fullName[0] : '?',
                        style: const TextStyle(fontSize: 32, color: Colors.white))
                    : null,
              ),
              const SizedBox(height: 10),
              Text(auth.fullName, style: Theme.of(context).textTheme.headlineMedium),
              Text(auth.role == 'admin' ? 'مدير' : 'موظف مبيعات',
                  style: const TextStyle(color: AppTheme.textSecondary)),
              const SizedBox(height: 16),

              // XP Bar
              XpBar(currentXp: auth.totalXp, level: auth.level, title: auth.title),
              const SizedBox(height: 16),

              // Stats row
              Row(
                children: [
                  Expanded(child: StatCard(label: 'XP', value: '${auth.totalXp}', icon: Icons.star, color: AppTheme.xpGreen)),
                  const SizedBox(width: 8),
                  Expanded(child: StatCard(label: 'المستوى', value: '${auth.level}', icon: Icons.trending_up, color: AppTheme.primary)),
                  const SizedBox(width: 8),
                  Expanded(child: CoinBadge(coins: auth.coins)),
                ],
              ),
              const SizedBox(height: 20),

              // Quick nav
              _navTile(Icons.edit, 'تعديل البروفايل', AppTheme.secondary, () =>
                  Navigator.push(context, MaterialPageRoute(builder: (_) => const EditProfileScreen()))),
              _navTile(Icons.leaderboard, 'المتصدرين', AppTheme.gold, () => Navigator.pushNamed(context, '/leaderboard')),
              _navTile(Icons.task_alt, 'المهام اليومية', AppTheme.secondary, () => Navigator.pushNamed(context, '/quests')),
              _navTile(Icons.store, 'المتجر', AppTheme.accent, () => Navigator.pushNamed(context, '/store')),
              _navTile(Icons.bolt, 'الطاقة والاستراحة', AppTheme.gold, () =>
                  Navigator.push(context, MaterialPageRoute(builder: (_) => const StaminaBreakRoomScreen()))),
              _navTile(Icons.shield, 'الفرق', AppTheme.primary, () =>
                  Navigator.push(context, MaterialPageRoute(builder: (_) => const SquadsScreen()))),
              _navTile(Icons.auto_awesome, 'المهارات', Colors.purple, () =>
                  Navigator.push(context, MaterialPageRoute(builder: (_) => const SkillsScreen()))),
              _navTile(Icons.map, 'خريطة الرحلة', AppTheme.secondary, () =>
                  Navigator.push(context, MaterialPageRoute(builder: (_) => const MapScreen()))),
              _navTile(Icons.emoji_events, 'الموسم', AppTheme.gold, () =>
                  Navigator.push(context, MaterialPageRoute(builder: (_) => const SeasonsScreen()))),
              _navTile(Icons.rss_feed, 'آخر الأحداث', Colors.blue, () =>
                  Navigator.push(context, MaterialPageRoute(builder: (_) => const ActivityFeedScreen()))),
              _navTile(Icons.fingerprint, 'الحضور', AppTheme.xpGreen, () =>
                  Navigator.push(context, MaterialPageRoute(builder: (_) => const AttendanceScreen()))),
              _navTile(Icons.folder, 'المستندات', Colors.orange, () =>
                  Navigator.push(context, MaterialPageRoute(builder: (_) => const DocumentsScreen()))),
              _navTile(Icons.apartment, 'العقارات', AppTheme.secondary, () =>
                  Navigator.push(context, MaterialPageRoute(builder: (_) => const ListingsScreen()))),
              const SizedBox(height: 20),

              // Badges
              Align(
                alignment: Alignment.centerRight,
                child: Text('الأوسمة', style: Theme.of(context).textTheme.titleMedium),
              ),
              const SizedBox(height: 8),
              _loadingBadges
                  ? const Center(child: CircularProgressIndicator())
                  : _badges.isEmpty
                      ? const Text('لا توجد أوسمة بعد', style: TextStyle(color: AppTheme.textSecondary))
                      : Wrap(
                          spacing: 10, runSpacing: 10,
                          children: _badges.map((b) => _badgeChip(b)).toList(),
                        ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _navTile(IconData icon, String label, Color color, VoidCallback onTap) {
    return Card(
      margin: const EdgeInsets.only(bottom: 8),
      child: ListTile(
        leading: Icon(icon, color: color),
        title: Text(label),
        trailing: const Icon(Icons.chevron_right, color: AppTheme.textSecondary),
        onTap: onTap,
      ),
    );
  }

  Widget _badgeChip(dynamic badge) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
      decoration: BoxDecoration(
        gradient: LinearGradient(colors: [AppTheme.gold.withOpacity(0.2), AppTheme.primary.withOpacity(0.2)]),
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: AppTheme.gold.withOpacity(0.4)),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          const Icon(Icons.military_tech, color: AppTheme.gold, size: 18),
          const SizedBox(width: 4),
          Text(badge['name'] ?? badge['badge_name'] ?? '', style: const TextStyle(fontSize: 12, color: AppTheme.gold)),
        ],
      ),
    );
  }
}
