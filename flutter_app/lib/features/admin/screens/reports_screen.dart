import 'package:flutter/material.dart';
import '../../../core/api/api_client.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/xp_bar.dart';
import '../../../core/widgets/shimmer_loading.dart';

class ReportsScreen extends StatefulWidget {
  const ReportsScreen({super.key});

  @override
  State<ReportsScreen> createState() => _ReportsScreenState();
}

class _ReportsScreenState extends State<ReportsScreen> {
  final _api = ApiClient();
  Map<String, dynamic>? _report;
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final resp = await _api.getWeeklyReport();
      setState(() {
        _report = resp['data'] ?? resp;
        _loading = false;
      });
    } catch (_) {
      setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('التقرير الأسبوعي')),
      body: _loading
          ? const SingleChildScrollView(child: Column(children: [ShimmerGrid(), ShimmerList(count: 4)]))
          : _report == null
              ? const Center(child: Text('لا يوجد تقرير', style: TextStyle(color: AppTheme.textSecondary)))
              : RefreshIndicator(
                  onRefresh: _load,
                  child: SingleChildScrollView(
                    physics: const AlwaysScrollableScrollPhysics(),
                    padding: const EdgeInsets.all(14),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        // Summary stats
                        GridView.count(
                          crossAxisCount: 2,
                          shrinkWrap: true,
                          physics: const NeverScrollableScrollPhysics(),
                          crossAxisSpacing: 10, mainAxisSpacing: 10,
                          childAspectRatio: 1.6,
                          children: [
                            StatCard(label: 'المكالمات', value: '${_report?['total_calls'] ?? 0}', icon: Icons.phone, color: AppTheme.secondary),
                            StatCard(label: 'الاجتماعات', value: '${_report?['total_meetings'] ?? 0}', icon: Icons.calendar_today, color: AppTheme.primary),
                            StatCard(label: 'الصفقات', value: '${_report?['total_deals'] ?? 0}', icon: Icons.handshake, color: AppTheme.xpGreen),
                            StatCard(label: 'قيمة الصفقات', value: '${_report?['deal_value'] ?? 0}', icon: Icons.attach_money, color: AppTheme.gold),
                          ],
                        ),
                        const SizedBox(height: 20),

                        // Top performers
                        if (_report?['top_performers'] != null) ...[
                          Text('الأفضل أداءً', style: Theme.of(context).textTheme.titleMedium),
                          const SizedBox(height: 8),
                          ...(_report!['top_performers'] as List).map((p) => Container(
                            margin: const EdgeInsets.only(bottom: 6),
                            padding: const EdgeInsets.all(10),
                            decoration: BoxDecoration(color: AppTheme.bgCard, borderRadius: BorderRadius.circular(10)),
                            child: Row(
                              children: [
                                CircleAvatar(radius: 16, backgroundColor: AppTheme.primary.withOpacity(0.3),
                                  child: Text((p['full_name'] ?? '?')[0], style: const TextStyle(color: Colors.white, fontSize: 12))),
                                const SizedBox(width: 10),
                                Expanded(child: Text(p['full_name'] ?? '', style: const TextStyle(fontSize: 13))),
                                Text('${p['score'] ?? p['total_xp'] ?? 0}', style: const TextStyle(color: AppTheme.xpGreen, fontWeight: FontWeight.bold)),
                              ],
                            ),
                          )),
                        ],
                      ],
                    ),
                  ),
                ),
    );
  }
}
