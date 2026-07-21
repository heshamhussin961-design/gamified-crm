import 'package:flutter/material.dart';
import '../../../core/api/api_client.dart';
import '../../../core/theme/app_theme.dart';

class LeaderboardScreen extends StatefulWidget {
  const LeaderboardScreen({super.key});

  @override
  State<LeaderboardScreen> createState() => _LeaderboardScreenState();
}

class _LeaderboardScreenState extends State<LeaderboardScreen> {
  final _api = ApiClient();
  List<dynamic> _entries = [];
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final resp = await _api.getLeaderboard();
      setState(() {
        _entries = resp['data'] ?? [];
        _loading = false;
      });
    } catch (_) {
      setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('المتصدرين')),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : RefreshIndicator(
              onRefresh: _load,
              child: ListView.builder(
                padding: const EdgeInsets.all(12),
                itemCount: _entries.length,
                itemBuilder: (ctx, i) {
                  final e = _entries[i];
                  final rank = i + 1;
                  final name = e['full_name'] ?? e['name'] ?? '';
                  final xp = e['total_xp'] ?? 0;
                  final level = e['level'] ?? 1;
                  final title = e['title'] ?? '';

                  Color? medalColor;
                  if (rank == 1) medalColor = AppTheme.gold;
                  if (rank == 2) medalColor = Colors.grey.shade300;
                  if (rank == 3) medalColor = Colors.brown.shade300;

                  return Container(
                    margin: const EdgeInsets.only(bottom: 8),
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: AppTheme.bgCard,
                      borderRadius: BorderRadius.circular(14),
                      border: rank <= 3 ? Border.all(color: medalColor!.withOpacity(0.5)) : null,
                    ),
                    child: Row(
                      children: [
                        // Rank
                        SizedBox(
                          width: 36,
                          child: rank <= 3
                              ? Icon(Icons.emoji_events, color: medalColor, size: 28)
                              : Text('#$rank', textAlign: TextAlign.center,
                                  style: const TextStyle(color: AppTheme.textSecondary, fontWeight: FontWeight.bold)),
                        ),
                        const SizedBox(width: 10),
                        // Avatar
                        CircleAvatar(
                          radius: 20,
                          backgroundColor: AppTheme.primary.withOpacity(0.3),
                          child: Text(name.isNotEmpty ? name[0] : '?', style: const TextStyle(color: Colors.white)),
                        ),
                        const SizedBox(width: 10),
                        // Name + title
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(name, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 14)),
                              Text('$title — المستوى $level', style: const TextStyle(color: AppTheme.textSecondary, fontSize: 12)),
                            ],
                          ),
                        ),
                        // XP
                        Column(
                          children: [
                            Text('$xp', style: const TextStyle(color: AppTheme.xpGreen, fontWeight: FontWeight.bold, fontSize: 16)),
                            const Text('XP', style: TextStyle(color: AppTheme.textSecondary, fontSize: 11)),
                          ],
                        ),
                      ],
                    ),
                  );
                },
              ),
            ),
    );
  }
}
