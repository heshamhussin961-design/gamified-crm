import 'package:flutter/material.dart';
import '../../../core/api/api_client.dart';
import '../../../core/theme/app_theme.dart';

class CompetitionsScreen extends StatefulWidget {
  const CompetitionsScreen({super.key});

  @override
  State<CompetitionsScreen> createState() => _CompetitionsScreenState();
}

class _CompetitionsScreenState extends State<CompetitionsScreen> {
  final _api = ApiClient();
  List<dynamic> _competitions = [];
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final resp = await _api.getCompetitions();
      setState(() {
        _competitions = resp['data'] ?? [];
        _loading = false;
      });
    } catch (_) {
      setState(() => _loading = false);
    }
  }

  void _showCreateDialog() {
    final nameCtrl = TextEditingController();
    final descCtrl = TextEditingController();
    String metric = 'total_xp';

    showDialog(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDialogState) => AlertDialog(
          backgroundColor: AppTheme.bgCard,
          title: const Text('إنشاء مسابقة'),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                TextField(
                  controller: nameCtrl,
                  decoration: const InputDecoration(hintText: 'اسم المسابقة'),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: descCtrl,
                  maxLines: 2,
                  decoration: const InputDecoration(hintText: 'الوصف'),
                ),
                const SizedBox(height: 10),
                DropdownButtonFormField<String>(
                  value: metric,
                  decoration: const InputDecoration(hintText: 'المقياس'),
                  dropdownColor: AppTheme.bgSurface,
                  items: const [
                    DropdownMenuItem(value: 'total_xp', child: Text('XP')),
                    DropdownMenuItem(value: 'total_calls', child: Text('المكالمات')),
                    DropdownMenuItem(value: 'total_deals', child: Text('الصفقات')),
                    DropdownMenuItem(value: 'total_meetings', child: Text('الاجتماعات')),
                  ],
                  onChanged: (v) => setDialogState(() => metric = v!),
                ),
              ],
            ),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('إلغاء')),
            ElevatedButton(
              onPressed: () async {
                try {
                  await _api.createCompetition({
                    'name': nameCtrl.text,
                    'description': descCtrl.text,
                    'metric': metric,
                    'duration_days': 7,
                  });
                  Navigator.pop(ctx);
                  _load();
                  ScaffoldMessenger.of(context).showSnackBar(
                    const SnackBar(content: Text('تم إنشاء المسابقة'), backgroundColor: AppTheme.xpGreen),
                  );
                } catch (e) {
                  ScaffoldMessenger.of(ctx).showSnackBar(
                    SnackBar(content: Text('خطأ: $e'), backgroundColor: AppTheme.danger),
                  );
                }
              },
              child: const Text('إنشاء'),
            ),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('المسابقات')),
      floatingActionButton: FloatingActionButton(
        backgroundColor: AppTheme.primary,
        onPressed: _showCreateDialog,
        child: const Icon(Icons.add),
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : RefreshIndicator(
              onRefresh: _load,
              child: _competitions.isEmpty
                  ? const Center(child: Text('لا توجد مسابقات', style: TextStyle(color: AppTheme.textSecondary)))
                  : ListView.builder(
                      padding: const EdgeInsets.all(12),
                      itemCount: _competitions.length,
                      itemBuilder: (_, i) => _compCard(_competitions[i]),
                    ),
            ),
    );
  }

  Widget _compCard(dynamic comp) {
    final name = comp['name'] ?? '';
    final desc = comp['description'] ?? '';
    final status = comp['status'] ?? 'active';
    final metric = comp['metric'] ?? '';
    final participants = comp['participants'] ?? comp['scores'] ?? [];
    final isActive = status == 'active';

    return Container(
      margin: const EdgeInsets.only(bottom: 10),
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: AppTheme.bgCard,
        borderRadius: BorderRadius.circular(14),
        border: isActive ? Border.all(color: AppTheme.gold.withOpacity(0.4)) : null,
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(Icons.emoji_events, color: isActive ? AppTheme.gold : AppTheme.textSecondary, size: 22),
              const SizedBox(width: 8),
              Expanded(child: Text(name, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 15))),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                decoration: BoxDecoration(
                  color: isActive ? AppTheme.xpGreen.withOpacity(0.15) : AppTheme.textSecondary.withOpacity(0.15),
                  borderRadius: BorderRadius.circular(8),
                ),
                child: Text(isActive ? 'نشطة' : status,
                    style: TextStyle(fontSize: 11, color: isActive ? AppTheme.xpGreen : AppTheme.textSecondary)),
              ),
            ],
          ),
          if (desc.isNotEmpty) ...[
            const SizedBox(height: 4),
            Text(desc, style: const TextStyle(color: AppTheme.textSecondary, fontSize: 13)),
          ],
          const SizedBox(height: 6),
          Text('المقياس: $metric', style: const TextStyle(color: AppTheme.textSecondary, fontSize: 12)),
          if (participants is List && participants.isNotEmpty) ...[
            const SizedBox(height: 8),
            const Text('المشاركين:', style: TextStyle(fontSize: 12, fontWeight: FontWeight.bold)),
            const SizedBox(height: 4),
            ...participants.take(5).map((p) => Padding(
              padding: const EdgeInsets.only(bottom: 2),
              child: Row(
                children: [
                  Text(p['full_name'] ?? p['name'] ?? '', style: const TextStyle(fontSize: 12)),
                  const Spacer(),
                  Text('${p['score'] ?? 0}', style: const TextStyle(color: AppTheme.xpGreen, fontSize: 12, fontWeight: FontWeight.bold)),
                ],
              ),
            )),
          ],
        ],
      ),
    );
  }
}
