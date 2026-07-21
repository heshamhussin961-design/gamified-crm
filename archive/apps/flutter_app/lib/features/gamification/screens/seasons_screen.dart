import 'package:flutter/material.dart';
import '../../../core/api/api_client.dart';
import '../../../core/theme/app_theme.dart';

class SeasonsScreen extends StatefulWidget {
  const SeasonsScreen({super.key});

  @override
  State<SeasonsScreen> createState() => _SeasonsScreenState();
}

class _SeasonsScreenState extends State<SeasonsScreen> {
  final _api = ApiClient();
  Map<String, dynamic>? _season;
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final resp = await _api.getActiveSeason();
      setState(() {
        _season = resp['data'] ?? resp;
        _loading = false;
      });
    } catch (_) {
      setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('الموسم الحالي')),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _season == null || _season!['id'] == null
              ? const Center(child: Text('لا يوجد موسم نشط', style: TextStyle(color: AppTheme.textSecondary)))
              : RefreshIndicator(
                  onRefresh: _load,
                  child: SingleChildScrollView(
                    physics: const AlwaysScrollableScrollPhysics(),
                    padding: const EdgeInsets.all(16),
                    child: Column(
                      children: [
                        // Season header
                        Container(
                          width: double.infinity,
                          padding: const EdgeInsets.all(20),
                          decoration: BoxDecoration(
                            gradient: LinearGradient(
                              colors: [AppTheme.primary.withOpacity(0.3), AppTheme.secondary.withOpacity(0.2)],
                            ),
                            borderRadius: BorderRadius.circular(16),
                          ),
                          child: Column(
                            children: [
                              const Icon(Icons.emoji_events, size: 48, color: AppTheme.gold),
                              const SizedBox(height: 8),
                              Text(_season!['name'] ?? 'الموسم', style: Theme.of(context).textTheme.headlineMedium),
                              const SizedBox(height: 4),
                              if (_season!['description'] != null)
                                Text(_season!['description'], textAlign: TextAlign.center,
                                    style: const TextStyle(color: AppTheme.textSecondary, fontSize: 13)),
                              const SizedBox(height: 12),
                              Row(
                                mainAxisAlignment: MainAxisAlignment.center,
                                children: [
                                  _infoChip('بداية', _formatDate(_season!['start_date'])),
                                  const SizedBox(width: 16),
                                  _infoChip('نهاية', _formatDate(_season!['end_date'])),
                                ],
                              ),
                            ],
                          ),
                        ),
                        const SizedBox(height: 20),

                        // Rewards
                        if (_season!['rewards'] != null) ...[
                          Align(alignment: Alignment.centerRight,
                            child: Text('المكافآت', style: Theme.of(context).textTheme.titleMedium)),
                          const SizedBox(height: 8),
                          ...(_season!['rewards'] as List? ?? []).map((r) => Card(
                            margin: const EdgeInsets.only(bottom: 8),
                            child: ListTile(
                              leading: const Icon(Icons.card_giftcard, color: AppTheme.gold),
                              title: Text(r['name'] ?? r['title'] ?? ''),
                              subtitle: Text(r['description'] ?? '', style: const TextStyle(fontSize: 12)),
                              trailing: Text('${r['xp_required'] ?? 0} XP', style: const TextStyle(color: AppTheme.xpGreen, fontWeight: FontWeight.bold)),
                            ),
                          )),
                        ],
                      ],
                    ),
                  ),
                ),
    );
  }

  Widget _infoChip(String label, String value) {
    return Column(
      children: [
        Text(label, style: const TextStyle(color: AppTheme.textSecondary, fontSize: 11)),
        Text(value, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13)),
      ],
    );
  }

  String _formatDate(dynamic d) {
    if (d == null) return '—';
    final s = d.toString();
    return s.length >= 10 ? s.substring(0, 10) : s;
  }
}
