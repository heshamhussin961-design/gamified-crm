import 'package:flutter/material.dart';
import '../api.dart';
import 'attendance_screen.dart';

class ProfileScreen extends StatefulWidget {
  const ProfileScreen({super.key});
  @override
  State<ProfileScreen> createState() => _ProfileScreenState();
}

class _ProfileScreenState extends State<ProfileScreen> {
  late Future<Map> _future;

  @override
  void initState() {
    super.initState();
    _future = Api.me();
  }

  @override
  Widget build(BuildContext context) {
    const gold = Color(0xFFD4AF37);
    return FutureBuilder<Map>(
      future: _future,
      builder: (context, snap) {
        if (snap.connectionState == ConnectionState.waiting) {
          return const Center(child: CircularProgressIndicator());
        }
        if (snap.hasError) {
          return Center(child: Text('خطأ: ${snap.error}', style: const TextStyle(color: Colors.red)));
        }
        final e = snap.data ?? {};
        return ListView(
          padding: const EdgeInsets.all(20),
          children: [
            const SizedBox(height: 12),
            CircleAvatar(
              radius: 46,
              backgroundColor: gold,
              child: Text((e['full_name'] ?? '?').toString().characters.first.toUpperCase(),
                  style: const TextStyle(fontSize: 40, color: Color(0xFF0D1126), fontWeight: FontWeight.bold)),
            ),
            const SizedBox(height: 16),
            Center(child: Text(e['full_name'] ?? '—', style: const TextStyle(fontSize: 22, fontWeight: FontWeight.bold))),
            Center(child: Text(e['title'] ?? e['role'] ?? '', style: const TextStyle(color: Colors.grey))),
            const SizedBox(height: 24),
            _stat('المستوى', '${e['level'] ?? 0}'),
            _stat('النقاط (XP)', '${e['total_xp'] ?? 0}'),
            _stat('العملات', '${e['syb_coins'] ?? 0}'),
            _stat('الصفقات', '${e['total_deals'] ?? 0}'),
            _stat('المكالمات', '${e['total_calls'] ?? 0}'),
            _stat('الرسائل', '${e['total_messages'] ?? 0}'),
            const SizedBox(height: 12),
            Card(
              child: ListTile(
                leading: const Icon(Icons.access_time_filled, color: gold),
                title: const Text('الحضور والانصراف'),
                trailing: const Icon(Icons.chevron_left),
                onTap: () => Navigator.push(context,
                    MaterialPageRoute(builder: (_) => Scaffold(
                        appBar: AppBar(title: const Text('الحضور')),
                        body: const AttendanceScreen()))),
              ),
            ),
          ],
        );
      },
    );
  }

  Widget _stat(String label, String value) => Card(
        child: ListTile(
          title: Text(label),
          trailing: Text(value, style: const TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
        ),
      );
}
