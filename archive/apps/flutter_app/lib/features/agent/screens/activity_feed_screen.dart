import 'package:flutter/material.dart';
import 'package:timeago/timeago.dart' as timeago;
import '../../../core/api/api_client.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/shimmer_loading.dart';

class ActivityFeedScreen extends StatefulWidget {
  const ActivityFeedScreen({super.key});

  @override
  State<ActivityFeedScreen> createState() => _ActivityFeedScreenState();
}

class _ActivityFeedScreenState extends State<ActivityFeedScreen> {
  final _api = ApiClient();
  List<dynamic> _events = [];
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final resp = await _api.getActivityFeed(limit: 50);
      setState(() {
        _events = resp['data']?['events'] ?? resp['events'] ?? resp['data'] ?? [];
        _loading = false;
      });
    } catch (_) {
      setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('آخر الأحداث')),
      body: _loading
          ? const ShimmerList(count: 8, itemHeight: 60)
          : RefreshIndicator(
              onRefresh: _load,
              child: _events.isEmpty
                  ? const Center(child: Text('لا توجد أحداث', style: TextStyle(color: AppTheme.textSecondary)))
                  : ListView.builder(
                      padding: const EdgeInsets.all(12),
                      itemCount: _events.length,
                      itemBuilder: (_, i) => _eventTile(_events[i]),
                    ),
            ),
    );
  }

  Widget _eventTile(dynamic e) {
    final type = e['event_type'] ?? e['action'] ?? '';
    final emp = e['employees'] as Map<String, dynamic>?;
    final name = emp?['full_name'] ?? e['employee_name'] ?? '';
    final avatar = emp?['avatar_url'];
    final time = e['created_at'] ?? '';
    final details = e['details'];

    IconData icon;
    Color color;
    String label;
    switch (type) {
      case 'call': icon = Icons.phone; color = AppTheme.secondary; label = 'سجّل مكالمة'; break;
      case 'meeting': icon = Icons.calendar_today; color = AppTheme.primary; label = 'عقد اجتماع'; break;
      case 'deal_closed': icon = Icons.handshake; color = AppTheme.xpGreen; label = 'أغلق صفقة'; break;
      case 'whatsapp': icon = Icons.chat; color = Colors.green; label = 'أرسل واتساب'; break;
      case 'level_up': icon = Icons.arrow_upward; color = AppTheme.gold; label = 'رفع المستوى'; break;
      case 'badge_earned': icon = Icons.military_tech; color = AppTheme.gold; label = 'حصل على وسام'; break;
      case 'purchase': icon = Icons.shopping_bag; color = AppTheme.accent; label = 'اشترى من المتجر'; break;
      default: icon = Icons.bolt; color = AppTheme.textSecondary; label = type;
    }

    return Container(
      margin: const EdgeInsets.only(bottom: 6),
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(color: AppTheme.bgCard, borderRadius: BorderRadius.circular(12)),
      child: Row(
        children: [
          CircleAvatar(
            radius: 18,
            backgroundColor: color.withOpacity(0.15),
            backgroundImage: avatar != null ? NetworkImage(avatar) : null,
            child: avatar == null ? Icon(icon, color: color, size: 18) : null,
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                RichText(text: TextSpan(
                  style: const TextStyle(fontSize: 13, fontFamily: 'Cairo'),
                  children: [
                    TextSpan(text: name, style: const TextStyle(fontWeight: FontWeight.bold)),
                    TextSpan(text: ' $label', style: const TextStyle(color: AppTheme.textSecondary)),
                  ],
                )),
                if (details is Map && details['deal_value'] != null)
                  Text('قيمة: ${details['deal_value']}', style: TextStyle(color: color, fontSize: 11)),
                if (time.isNotEmpty)
                  Text(_timeAgo(time), style: const TextStyle(color: AppTheme.textSecondary, fontSize: 11)),
              ],
            ),
          ),
        ],
      ),
    );
  }

  String _timeAgo(String dateStr) {
    try {
      return timeago.format(DateTime.parse(dateStr), locale: 'ar');
    } catch (_) {
      return dateStr.length > 16 ? dateStr.substring(0, 16) : dateStr;
    }
  }
}
