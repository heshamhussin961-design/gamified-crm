import 'package:flutter/material.dart';
import '../api.dart';

class PartnershipsScreen extends StatefulWidget {
  const PartnershipsScreen({super.key});
  @override
  State<PartnershipsScreen> createState() => _PartnershipsScreenState();
}

class _PartnershipsScreenState extends State<PartnershipsScreen> {
  Map? _my;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final m = await Api.ptMy();
      if (mounted) setState(() => _my = m);
    } catch (_) {
      if (mounted) setState(() => _my = {});
    }
  }

  Future<void> _act(Future<void> Function() action, String okMsg) async {
    setState(() => _busy = true);
    try {
      await action();
      _snack(okMsg);
      await _load();
    } catch (e) {
      _snack(e.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _snack(String m) {
    if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(m)));
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('الشراكات')),
      body: _my == null
          ? const Center(child: CircularProgressIndicator())
          : RefreshIndicator(
              onRefresh: _load,
              child: ListView(
                padding: const EdgeInsets.all(12),
                children: [
                  _section('دعوات واردة'),
                  ..._invites(),
                  const SizedBox(height: 16),
                  _section('شراكات نشطة'),
                  ..._active(),
                ],
              ),
            ),
    );
  }

  Widget _section(String t) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 8),
        child: Text(t, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 16, color: Color(0xFFB8860B))),
      );

  List<Widget> _invites() {
    final invites = (_my?['pending_invites'] ?? _my?['invites'] ?? []) as List? ?? [];
    if (invites.isEmpty) return [const Padding(padding: EdgeInsets.all(8), child: Text('لا توجد دعوات', style: TextStyle(color: Colors.grey)))];
    return invites.map((raw) {
      final inv = raw as Map;
      final id = inv['id']?.toString() ?? '';
      return Card(
        child: ListTile(
          title: Text(inv['requester_name'] ?? inv['partner_name'] ?? 'دعوة شراكة'),
          subtitle: Text('حصتك: ${inv['partner_share'] ?? '-'}%'),
          trailing: Row(mainAxisSize: MainAxisSize.min, children: [
            TextButton(onPressed: _busy ? null : () => _act(() => Api.ptAccept(id), 'الشراكة بقت نشطة 🎉'), child: const Text('قبول')),
            TextButton(onPressed: _busy ? null : () => _act(() => Api.ptReject(id), 'تم الرفض'), child: const Text('رفض', style: TextStyle(color: Colors.red))),
          ]),
        ),
      );
    }).toList();
  }

  List<Widget> _active() {
    final active = (_my?['active'] ?? _my?['partnerships'] ?? []) as List? ?? [];
    if (active.isEmpty) return [const Padding(padding: EdgeInsets.all(8), child: Text('لا توجد شراكات نشطة', style: TextStyle(color: Colors.grey)))];
    return active.map((raw) {
      final p = raw as Map;
      final id = p['id']?.toString() ?? '';
      return Card(
        child: ListTile(
          leading: const Icon(Icons.handshake_outlined, color: Color(0xFFD4AF37)),
          title: Text(p['partner_name'] ?? p['requester_name'] ?? 'شريك'),
          subtitle: Text('حصتك: ${p['my_share'] ?? p['requester_share'] ?? '-'}%'),
          trailing: TextButton(
            onPressed: _busy ? null : () => _act(() => Api.ptEnd(id), 'تم فسخ الشراكة'),
            child: const Text('فسخ', style: TextStyle(color: Colors.red)),
          ),
        ),
      );
    }).toList();
  }
}
