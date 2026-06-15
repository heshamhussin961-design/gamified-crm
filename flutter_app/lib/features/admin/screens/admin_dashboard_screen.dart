import 'package:flutter/material.dart';
import 'package:fl_chart/fl_chart.dart';
import '../../../core/api/api_client.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/xp_bar.dart';
import '../../../core/widgets/shimmer_loading.dart';
import 'reports_screen.dart';

class AdminDashboardScreen extends StatefulWidget {
  const AdminDashboardScreen({super.key});

  @override
  State<AdminDashboardScreen> createState() => _AdminDashboardScreenState();
}

class _AdminDashboardScreenState extends State<AdminDashboardScreen> {
  final _api = ApiClient();
  Map<String, dynamic>? _stats;
  List<dynamic> _activity = [];
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final results = await Future.wait([
        _api.getAdminStats(),
        _api.getActivityFeed(limit: 15),
      ]);
      setState(() {
        // /api/admin/dashboard/stats returns {data: {...}} or direct stats
        final statsResp = results[0];
        _stats = statsResp['data'] ?? statsResp;
        // /api/feed returns {data: {events: [...]}}
        final feedResp = results[1];
        _activity = feedResp['data']?['events'] ?? feedResp['events'] ?? feedResp['data'] ?? [];
        _loading = false;
      });
    } catch (_) {
      setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('لوحة التحكم'),
        actions: [
          IconButton(icon: const Icon(Icons.emoji_events), onPressed: () => Navigator.pushNamed(context, '/admin/competitions')),
          IconButton(icon: const Icon(Icons.assessment), onPressed: () =>
              Navigator.push(context, MaterialPageRoute(builder: (_) => const ReportsScreen()))),
          IconButton(icon: const Icon(Icons.refresh), onPressed: _load),
        ],
      ),
      body: _loading
          ? const SingleChildScrollView(child: Column(children: [ShimmerGrid(), ShimmerList(count: 4)]))
          : RefreshIndicator(
              onRefresh: _load,
              child: SingleChildScrollView(
                physics: const AlwaysScrollableScrollPhysics(),
                padding: const EdgeInsets.all(14),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    // Stats grid
                    GridView.count(
                      crossAxisCount: 2,
                      shrinkWrap: true,
                      physics: const NeverScrollableScrollPhysics(),
                      crossAxisSpacing: 10, mainAxisSpacing: 10,
                      childAspectRatio: 1.6,
                      children: [
                        StatCard(label: 'إجمالي العملاء', value: '${_stats?['total_leads'] ?? 0}', icon: Icons.contacts, color: AppTheme.secondary),
                        StatCard(label: 'الموظفين', value: '${_stats?['total_employees'] ?? 0}', icon: Icons.people, color: AppTheme.primary),
                        StatCard(label: 'الصفقات المغلقة', value: '${_stats?['total_deals'] ?? _stats?['closed_deals'] ?? 0}', icon: Icons.handshake, color: AppTheme.xpGreen),
                        StatCard(label: 'المكالمات اليوم', value: '${_stats?['calls_today'] ?? _stats?['total_calls'] ?? 0}', icon: Icons.phone, color: AppTheme.gold),
                        StatCard(label: 'الاجتماعات', value: '${_stats?['meetings_today'] ?? _stats?['total_meetings'] ?? 0}', icon: Icons.calendar_today, color: AppTheme.accent),
                        StatCard(label: 'واتساب', value: '${_stats?['whatsapp_today'] ?? _stats?['total_whatsapp'] ?? 0}', icon: Icons.chat, color: Colors.green),
                      ],
                    ),
                    const SizedBox(height: 20),

                    // Pipeline funnel chart
                    if (_stats?['funnel'] != null || _stats?['pipeline'] != null) ...[
                      Text('قمع المبيعات', style: Theme.of(context).textTheme.titleMedium),
                      const SizedBox(height: 8),
                      Container(
                        height: 200,
                        padding: const EdgeInsets.all(12),
                        decoration: BoxDecoration(color: AppTheme.bgCard, borderRadius: BorderRadius.circular(14)),
                        child: _buildPipelineChart(),
                      ),
                      const SizedBox(height: 20),
                    ],

                    // Top performers
                    if (_stats?['top_hunters'] != null) ...[
                      Text('أفضل الموظفين', style: Theme.of(context).textTheme.titleMedium),
                      const SizedBox(height: 8),
                      ...(_stats!['top_hunters'] as List).take(5).map((h) => Container(
                        margin: const EdgeInsets.only(bottom: 6),
                        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                        decoration: BoxDecoration(color: AppTheme.bgCard, borderRadius: BorderRadius.circular(10)),
                        child: Row(
                          children: [
                            CircleAvatar(radius: 16, backgroundColor: AppTheme.primary.withOpacity(0.3),
                              child: Text((h['full_name'] ?? '?')[0], style: const TextStyle(color: Colors.white, fontSize: 12))),
                            const SizedBox(width: 10),
                            Expanded(child: Text(h['full_name'] ?? '', style: const TextStyle(fontSize: 13))),
                            Text('${h['total_xp'] ?? 0} XP', style: const TextStyle(color: AppTheme.xpGreen, fontWeight: FontWeight.bold, fontSize: 12)),
                          ],
                        ),
                      )),
                      const SizedBox(height: 20),
                    ],

                    // Recent activity
                    Text('آخر النشاطات', style: Theme.of(context).textTheme.titleMedium),
                    const SizedBox(height: 8),
                    if (_activity.isEmpty)
                      const Text('لا يوجد نشاط', style: TextStyle(color: AppTheme.textSecondary))
                    else
                      ..._activity.map((a) => _activityTile(a)),
                  ],
                ),
              ),
            ),
    );
  }

  Widget _buildPipelineChart() {
    final pipeline = _stats?['funnel'] ?? _stats?['pipeline'];
    if (pipeline == null) return const SizedBox();

    final Map<String, int> data = {};
    if (pipeline is List) {
      for (final row in pipeline) {
        data[row['status'] ?? ''] = row['count'] ?? 0;
      }
    } else if (pipeline is Map) {
      pipeline.forEach((k, v) => data[k.toString()] = v is int ? v : 0);
    }

    final labels = ['new', 'contacted', 'interested', 'negotiation', 'closed_won', 'closed_lost'];
    final shortLabels = ['جديد', 'تواصل', 'مهتم', 'تفاوض', 'مكسب', 'خسارة'];
    final colors = [AppTheme.secondary, Colors.blue, AppTheme.gold, Colors.orange, AppTheme.xpGreen, AppTheme.danger];

    return BarChart(
      BarChartData(
        alignment: BarChartAlignment.spaceAround,
        maxY: data.values.fold(0, (a, b) => a > b ? a : b).toDouble() * 1.2 + 1,
        barGroups: List.generate(labels.length, (i) => BarChartGroupData(
          x: i,
          barRods: [BarChartRodData(
            toY: (data[labels[i]] ?? 0).toDouble(),
            color: colors[i],
            width: 16,
            borderRadius: const BorderRadius.vertical(top: Radius.circular(4)),
          )],
        )),
        titlesData: FlTitlesData(
          leftTitles: const AxisTitles(sideTitles: SideTitles(showTitles: false)),
          rightTitles: const AxisTitles(sideTitles: SideTitles(showTitles: false)),
          topTitles: const AxisTitles(sideTitles: SideTitles(showTitles: false)),
          bottomTitles: AxisTitles(sideTitles: SideTitles(
            showTitles: true,
            getTitlesWidget: (val, _) {
              final idx = val.toInt();
              if (idx < 0 || idx >= shortLabels.length) return const SizedBox();
              return Padding(
                padding: const EdgeInsets.only(top: 4),
                child: Text(shortLabels[idx], style: const TextStyle(fontSize: 10, color: AppTheme.textSecondary)),
              );
            },
          )),
        ),
        gridData: const FlGridData(show: false),
        borderData: FlBorderData(show: false),
      ),
    );
  }

  Widget _activityTile(dynamic a) {
    final action = a['action'] ?? '';
    final name = a['employee_name'] ?? a['full_name'] ?? '';
    final xp = a['xp_earned'] ?? 0;
    final time = a['created_at'] ?? '';

    IconData icon;
    Color color;
    switch (action) {
      case 'call': icon = Icons.phone; color = AppTheme.secondary; break;
      case 'meeting': icon = Icons.calendar_today; color = AppTheme.primary; break;
      case 'deal': icon = Icons.handshake; color = AppTheme.xpGreen; break;
      case 'whatsapp': icon = Icons.chat; color = Colors.green; break;
      default: icon = Icons.bolt; color = AppTheme.gold;
    }

    return Container(
      margin: const EdgeInsets.only(bottom: 6),
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
      decoration: BoxDecoration(color: AppTheme.bgCard, borderRadius: BorderRadius.circular(10)),
      child: Row(
        children: [
          Icon(icon, color: color, size: 20),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('$name — $action', style: const TextStyle(fontSize: 13)),
                if (time.isNotEmpty) Text(time.toString().substring(0, 16), style: const TextStyle(color: AppTheme.textSecondary, fontSize: 11)),
              ],
            ),
          ),
          if (xp > 0)
            Text('+$xp XP', style: const TextStyle(color: AppTheme.xpGreen, fontWeight: FontWeight.bold, fontSize: 12)),
        ],
      ),
    );
  }
}
