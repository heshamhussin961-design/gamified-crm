import 'package:flutter/material.dart';
import '../../../core/api/api_client.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/shimmer_loading.dart';

class SkillsScreen extends StatefulWidget {
  const SkillsScreen({super.key});

  @override
  State<SkillsScreen> createState() => _SkillsScreenState();
}

class _SkillsScreenState extends State<SkillsScreen> {
  final _api = ApiClient();
  List<dynamic> _skills = [];
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final resp = await _api.getSkills();
      setState(() {
        _skills = resp['data'] ?? resp['skills'] ?? [];
        _loading = false;
      });
    } catch (_) {
      setState(() => _loading = false);
    }
  }

  Future<void> _unlock(dynamic skill) async {
    final id = (skill['id'] ?? '').toString();
    final cost = skill['cost'] ?? skill['coin_cost'] ?? 0;

    final confirmed = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: AppTheme.bgCard,
        title: Text('فتح مهارة: ${skill['name'] ?? ''}'),
        content: Text('التكلفة: $cost عملة'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('إلغاء')),
          ElevatedButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('فتح')),
        ],
      ),
    );

    if (confirmed != true) return;
    try {
      await _api.unlockSkill(id);
      await _load();
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('تم فتح المهارة!'), backgroundColor: AppTheme.xpGreen));
    } catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('$e'), backgroundColor: AppTheme.danger));
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('شجرة المهارات')),
      body: _loading
          ? const ShimmerList(count: 6)
          : RefreshIndicator(
              onRefresh: _load,
              child: _skills.isEmpty
                  ? const Center(child: Text('لا توجد مهارات', style: TextStyle(color: AppTheme.textSecondary)))
                  : ListView.builder(
                      padding: const EdgeInsets.all(12),
                      itemCount: _skills.length,
                      itemBuilder: (_, i) => _skillCard(_skills[i]),
                    ),
            ),
    );
  }

  Widget _skillCard(dynamic s) {
    final name = s['name'] ?? '';
    final desc = s['description'] ?? '';
    final unlocked = s['unlocked'] == true || s['is_unlocked'] == true;
    final cost = s['cost'] ?? s['coin_cost'] ?? 0;
    final levelReq = s['level_required'] ?? 0;
    final icon = s['icon'] ?? 'bolt';

    return Card(
      margin: const EdgeInsets.only(bottom: 8),
      child: ListTile(
        leading: CircleAvatar(
          backgroundColor: unlocked ? AppTheme.xpGreen.withOpacity(0.2) : AppTheme.bgSurface,
          child: Icon(
            unlocked ? Icons.check_circle : _iconFromName(icon),
            color: unlocked ? AppTheme.xpGreen : AppTheme.textSecondary,
          ),
        ),
        title: Text(name, style: TextStyle(
          fontWeight: FontWeight.bold,
          color: unlocked ? Colors.white : AppTheme.textSecondary,
        )),
        subtitle: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            if (desc.isNotEmpty) Text(desc, style: const TextStyle(fontSize: 11, color: AppTheme.textSecondary)),
            if (!unlocked) Text('مستوى $levelReq • $cost عملة', style: const TextStyle(fontSize: 11, color: AppTheme.gold)),
          ],
        ),
        trailing: unlocked
            ? const Icon(Icons.lock_open, color: AppTheme.xpGreen, size: 20)
            : IconButton(icon: const Icon(Icons.lock, color: AppTheme.gold, size: 20), onPressed: () => _unlock(s)),
      ),
    );
  }

  IconData _iconFromName(String name) {
    switch (name) {
      case 'phone': return Icons.phone;
      case 'chat': return Icons.chat;
      case 'deal': return Icons.handshake;
      case 'star': return Icons.star;
      case 'speed': return Icons.speed;
      default: return Icons.bolt;
    }
  }
}
