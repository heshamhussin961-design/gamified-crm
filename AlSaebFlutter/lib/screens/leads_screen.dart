import 'package:flutter/material.dart';
import '../api.dart';
import 'lead_detail_screen.dart';

class LeadsScreen extends StatefulWidget {
  const LeadsScreen({super.key});
  @override
  State<LeadsScreen> createState() => LeadsScreenState();
}

class LeadsScreenState extends State<LeadsScreen> {
  late Future<List> _future;

  @override
  void initState() {
    super.initState();
    _future = Api.leads();
  }

  /// عام — عشان HomeScreen يقدر يحدّث القائمة بعد إضافة عميل
  void reload() {
    setState(() => _future = Api.leads());
  }

  Future<void> _refresh() async {
    setState(() => _future = Api.leads());
    await _future;
  }

  String _fmtDate(String? iso) {
    if (iso == null || iso.isEmpty) return '';
    try {
      final d = DateTime.parse(iso).toLocal();
      String two(int n) => n.toString().padLeft(2, '0');
      return '${two(d.day)}-${two(d.month)}-${d.year}  ${two(d.hour)}:${two(d.minute)}';
    } catch (_) {
      return iso.length >= 10 ? iso.substring(0, 10) : iso;
    }
  }

  @override
  Widget build(BuildContext context) {
    return RefreshIndicator(
      onRefresh: _refresh,
      child: FutureBuilder<List>(
        future: _future,
        builder: (context, snap) {
          if (snap.connectionState == ConnectionState.waiting) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snap.hasError) {
            return ListView(children: [
              const SizedBox(height: 120),
              Center(child: Text('خطأ: ${snap.error}', style: const TextStyle(color: Colors.red))),
            ]);
          }
          final leads = snap.data ?? [];
          if (leads.isEmpty) {
            return ListView(children: const [
              SizedBox(height: 120),
              Center(child: Text('لا يوجد عملاء بعد')),
            ]);
          }
          return ListView.separated(
            padding: const EdgeInsets.all(12),
            itemCount: leads.length,
            separatorBuilder: (_, __) => const SizedBox(height: 8),
            itemBuilder: (context, i) {
              final l = leads[i] as Map;
              return Card(
                child: ListTile(
                  onTap: () async {
                    await Navigator.push(context,
                        MaterialPageRoute(builder: (_) => LeadDetailScreen(lead: l)));
                    _refresh();
                  },
                  leading: CircleAvatar(
                    backgroundColor: const Color(0xFFD4AF37),
                    child: Text((l['name'] ?? '?').toString().characters.first.toUpperCase(),
                        style: const TextStyle(color: Color(0xFF0D1126), fontWeight: FontWeight.bold)),
                  ),
                  title: Text(l['name'] ?? '—', style: const TextStyle(fontWeight: FontWeight.bold)),
                  subtitle: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(l['phone'] ?? ''),
                      if (l['created_at'] != null)
                        Text('أُضيف: ${_fmtDate(l['created_at'])}',
                            style: const TextStyle(fontSize: 12, color: Colors.grey)),
                    ],
                  ),
                  trailing: Chip(
                    label: Text(l['status'] ?? 'new', style: const TextStyle(fontSize: 11)),
                    padding: EdgeInsets.zero,
                  ),
                ),
              );
            },
          );
        },
      ),
    );
  }
}
