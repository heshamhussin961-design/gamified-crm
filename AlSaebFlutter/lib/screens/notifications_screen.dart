import 'package:flutter/material.dart';
import '../api.dart';

class NotificationsScreen extends StatefulWidget {
  const NotificationsScreen({super.key});
  @override
  State<NotificationsScreen> createState() => _NotificationsScreenState();
}

class _NotificationsScreenState extends State<NotificationsScreen> {
  late Future<List> _future;

  @override
  void initState() {
    super.initState();
    _future = Api.notifications();
  }

  Future<void> _refresh() async {
    setState(() => _future = Api.notifications());
    await _future;
  }

  String _fmt(String? iso) {
    if (iso == null || iso.isEmpty) return '';
    try {
      final d = DateTime.parse(iso).toLocal();
      String t(int n) => n.toString().padLeft(2, '0');
      return '${t(d.day)}-${t(d.month)}  ${t(d.hour)}:${t(d.minute)}';
    } catch (_) {
      return iso.length >= 16 ? iso.substring(0, 16) : iso;
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('الإشعارات')),
      body: RefreshIndicator(
        onRefresh: _refresh,
        child: FutureBuilder<List>(
          future: _future,
          builder: (context, snap) {
            if (snap.connectionState == ConnectionState.waiting) {
              return const Center(child: CircularProgressIndicator());
            }
            final items = snap.data ?? [];
            if (items.isEmpty) {
              return ListView(children: const [
                SizedBox(height: 120),
                Center(child: Text('لا توجد إشعارات')),
              ]);
            }
            return ListView.separated(
              padding: const EdgeInsets.all(12),
              itemCount: items.length,
              separatorBuilder: (_, __) => const Divider(height: 1),
              itemBuilder: (context, i) {
                final n = items[i] as Map;
                return ListTile(
                  leading: const CircleAvatar(
                    backgroundColor: Color(0xFFD4AF37),
                    child: Icon(Icons.notifications, color: Color(0xFF0D1126)),
                  ),
                  title: Text(n['title'] ?? n['message'] ?? 'إشعار'),
                  subtitle: n['body'] != null || n['created_at'] != null
                      ? Text([
                          if (n['body'] != null) n['body'],
                          if (n['created_at'] != null) _fmt(n['created_at']),
                        ].join('\n'))
                      : null,
                );
              },
            );
          },
        ),
      ),
    );
  }
}
