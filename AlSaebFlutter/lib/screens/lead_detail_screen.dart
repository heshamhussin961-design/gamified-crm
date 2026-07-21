import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';
import '../api.dart';

class LeadDetailScreen extends StatefulWidget {
  final Map lead;
  const LeadDetailScreen({super.key, required this.lead});
  @override
  State<LeadDetailScreen> createState() => _LeadDetailScreenState();
}

class _LeadDetailScreenState extends State<LeadDetailScreen> {
  late String _status;
  List? _notes;
  final _noteCtrl = TextEditingController();
  bool _savingNote = false;

  @override
  void initState() {
    super.initState();
    _status = widget.lead['status'] ?? 'new';
    _loadNotes();
  }

  String get _leadId => widget.lead['id']?.toString() ?? '';

  Future<void> _loadNotes() async {
    try {
      final n = await Api.notes(_leadId);
      if (mounted) setState(() => _notes = n);
    } catch (_) {
      if (mounted) setState(() => _notes = []);
    }
  }

  String _digits(String? phone) => (phone ?? '').replaceAll(RegExp(r'[^0-9]'), '');

  Future<void> _call() async {
    final ph = _digits(widget.lead['phone']);
    if (ph.isEmpty) return;
    await launchUrl(Uri.parse('tel:$ph'));
    try { await Api.logCall(_leadId); } catch (_) {}
  }

  Future<void> _whatsapp() async {
    final ph = _digits(widget.lead['phone']);
    if (ph.isEmpty) return;
    await launchUrl(Uri.parse('https://wa.me/$ph'), mode: LaunchMode.externalApplication);
    try { await Api.logWhatsapp(_leadId); } catch (_) {}
  }

  Future<void> _changeStatus(String k) async {
    setState(() => _status = k);
    try {
      await Api.setStatus(_leadId, k);
      _snack('تم تحديث الحالة ✅');
    } catch (e) {
      _snack(e.toString());
    }
  }

  Future<void> _addNote() async {
    final t = _noteCtrl.text.trim();
    if (t.isEmpty) return;
    setState(() => _savingNote = true);
    try {
      await Api.addNote(_leadId, t);
      _noteCtrl.clear();
      await _loadNotes();
    } catch (e) {
      _snack(e.toString());
    } finally {
      if (mounted) setState(() => _savingNote = false);
    }
  }

  void _snack(String m) {
    if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(m)));
  }

  @override
  Widget build(BuildContext context) {
    const gold = Color(0xFFD4AF37);
    final l = widget.lead;
    return Scaffold(
      appBar: AppBar(title: Text(l['name'] ?? 'تفاصيل العميل')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Text(l['name'] ?? '—', style: const TextStyle(fontSize: 24, fontWeight: FontWeight.bold)),
          if (l['phone'] != null) Text(l['phone'], style: const TextStyle(color: Colors.grey, fontSize: 16)),
          if (l['source'] != null) Text('المصدر: ${l['source']}', style: const TextStyle(color: Colors.grey)),
          const SizedBox(height: 20),
          Row(children: [
            Expanded(
              child: ElevatedButton.icon(
                onPressed: _call,
                icon: const Icon(Icons.call),
                label: const Text('اتصال'),
                style: ElevatedButton.styleFrom(backgroundColor: Colors.green, foregroundColor: Colors.white),
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: ElevatedButton.icon(
                onPressed: _whatsapp,
                icon: const Icon(Icons.chat),
                label: const Text('واتساب'),
                style: ElevatedButton.styleFrom(backgroundColor: const Color(0xFF25D366), foregroundColor: Colors.white),
              ),
            ),
          ]),
          const SizedBox(height: 20),
          const Text('الحالة', style: TextStyle(fontWeight: FontWeight.bold)),
          const SizedBox(height: 6),
          DropdownButtonFormField<String>(
            value: leadStatuses.containsKey(_status) ? _status : 'new',
            items: leadStatuses.entries
                .map((e) => DropdownMenuItem(value: e.key, child: Text(e.value)))
                .toList(),
            onChanged: (v) { if (v != null) _changeStatus(v); },
            decoration: const InputDecoration(border: OutlineInputBorder()),
          ),
          const SizedBox(height: 24),
          const Text('الملاحظات', style: TextStyle(fontWeight: FontWeight.bold, color: gold, fontSize: 16)),
          const SizedBox(height: 8),
          Row(children: [
            Expanded(
              child: TextField(
                controller: _noteCtrl,
                maxLines: 3,
                minLines: 1,
                decoration: const InputDecoration(hintText: 'اكتب ملاحظة...', border: OutlineInputBorder()),
              ),
            ),
            const SizedBox(width: 8),
            IconButton.filled(
              onPressed: _savingNote ? null : _addNote,
              icon: _savingNote
                  ? const SizedBox(height: 18, width: 18, child: CircularProgressIndicator(strokeWidth: 2))
                  : const Icon(Icons.send),
            ),
          ]),
          const SizedBox(height: 12),
          if (_notes == null)
            const Center(child: Padding(padding: EdgeInsets.all(16), child: CircularProgressIndicator()))
          else if (_notes!.isEmpty)
            const Padding(padding: EdgeInsets.all(16), child: Text('لا توجد ملاحظات بعد', style: TextStyle(color: Colors.grey)))
          else
            ..._notes!.map((n) {
              final note = n is Map ? (n['note'] ?? n['text'] ?? '').toString() : n.toString();
              final when = n is Map ? (n['created_at'] ?? '').toString() : '';
              return Card(
                child: ListTile(
                  leading: const Icon(Icons.sticky_note_2_outlined, color: gold),
                  title: Text(note),
                  subtitle: when.isNotEmpty ? Text(_fmt(when), style: const TextStyle(fontSize: 12)) : null,
                ),
              );
            }),
        ],
      ),
    );
  }

  String _fmt(String iso) {
    try {
      final d = DateTime.parse(iso).toLocal();
      String t(int n) => n.toString().padLeft(2, '0');
      return '${t(d.day)}-${t(d.month)}-${d.year}  ${t(d.hour)}:${t(d.minute)}';
    } catch (_) {
      return iso.length >= 16 ? iso.substring(0, 16) : iso;
    }
  }
}
