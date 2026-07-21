import 'package:flutter/material.dart';
import '../../../core/api/api_client.dart';
import '../../../core/theme/app_theme.dart';

class QuestsScreen extends StatefulWidget {
  const QuestsScreen({super.key});

  @override
  State<QuestsScreen> createState() => _QuestsScreenState();
}

class _QuestsScreenState extends State<QuestsScreen> {
  final _api = ApiClient();
  List<dynamic> _quests = [];
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final resp = await _api.getQuests();
      setState(() {
        _quests = resp['data'] ?? [];
        _loading = false;
      });
    } catch (_) {
      setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('المهام اليومية')),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : RefreshIndicator(
              onRefresh: _load,
              child: _quests.isEmpty
                  ? const Center(child: Text('لا توجد مهام اليوم', style: TextStyle(color: AppTheme.textSecondary)))
                  : ListView.builder(
                      padding: const EdgeInsets.all(12),
                      itemCount: _quests.length,
                      itemBuilder: (_, i) => _questCard(_quests[i]),
                    ),
            ),
    );
  }

  Widget _questCard(dynamic q) {
    final title = q['title'] ?? q['quest_title'] ?? '';
    final desc = q['description'] ?? '';
    final progress = (q['progress'] ?? 0).toInt();
    final target = (q['target'] ?? 1).toInt();
    final xpReward = q['xp_reward'] ?? 0;
    final coinReward = q['coin_reward'] ?? 0;
    final completed = q['completed'] == true || progress >= target;
    final pct = target > 0 ? (progress / target).clamp(0.0, 1.0) : 0.0;

    return Container(
      margin: const EdgeInsets.only(bottom: 10),
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: AppTheme.bgCard,
        borderRadius: BorderRadius.circular(14),
        border: completed ? Border.all(color: AppTheme.xpGreen.withOpacity(0.5)) : null,
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(completed ? Icons.check_circle : Icons.radio_button_unchecked,
                  color: completed ? AppTheme.xpGreen : AppTheme.textSecondary, size: 22),
              const SizedBox(width: 8),
              Expanded(child: Text(title, style: TextStyle(
                fontWeight: FontWeight.bold, fontSize: 14,
                decoration: completed ? TextDecoration.lineThrough : null,
              ))),
            ],
          ),
          if (desc.isNotEmpty) ...[
            const SizedBox(height: 4),
            Padding(
              padding: const EdgeInsets.only(right: 30),
              child: Text(desc, style: const TextStyle(color: AppTheme.textSecondary, fontSize: 12)),
            ),
          ],
          const SizedBox(height: 8),
          // Progress bar
          Row(
            children: [
              Expanded(
                child: ClipRRect(
                  borderRadius: BorderRadius.circular(6),
                  child: LinearProgressIndicator(
                    value: pct.toDouble(),
                    minHeight: 6,
                    backgroundColor: AppTheme.bgSurface,
                    valueColor: AlwaysStoppedAnimation(completed ? AppTheme.xpGreen : AppTheme.primary),
                  ),
                ),
              ),
              const SizedBox(width: 8),
              Text('$progress/$target', style: const TextStyle(fontSize: 12, color: AppTheme.textSecondary)),
            ],
          ),
          const SizedBox(height: 6),
          // Rewards
          Row(
            children: [
              if (xpReward > 0) ...[
                const Icon(Icons.star, size: 14, color: AppTheme.xpGreen),
                Text(' $xpReward XP', style: const TextStyle(fontSize: 12, color: AppTheme.xpGreen)),
                const SizedBox(width: 12),
              ],
              if (coinReward > 0) ...[
                const Icon(Icons.monetization_on, size: 14, color: AppTheme.gold),
                Text(' $coinReward', style: const TextStyle(fontSize: 12, color: AppTheme.gold)),
              ],
            ],
          ),
        ],
      ),
    );
  }
}
