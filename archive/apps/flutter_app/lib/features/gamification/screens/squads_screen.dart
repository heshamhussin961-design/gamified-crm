import 'package:flutter/material.dart';
import '../../../core/api/api_client.dart';
import '../../../core/theme/app_theme.dart';

class SquadsScreen extends StatefulWidget {
  const SquadsScreen({super.key});

  @override
  State<SquadsScreen> createState() => _SquadsScreenState();
}

class _SquadsScreenState extends State<SquadsScreen> {
  final _api = ApiClient();
  List<dynamic> _squads = [];
  Map<String, dynamic>? _mySquad;
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final results = await Future.wait([_api.getSquads(), _api.getMySquad()]);
      setState(() {
        _squads = results[0]['data'] ?? [];
        _mySquad = results[1]['data'];
        _loading = false;
      });
    } catch (_) {
      setState(() => _loading = false);
    }
  }

  void _showCreateDialog() {
    final nameCtrl = TextEditingController();
    final mottoCtrl = TextEditingController();

    showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: AppTheme.bgCard,
        title: const Text('إنشاء فريق'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            TextField(controller: nameCtrl, decoration: const InputDecoration(hintText: 'اسم الفريق')),
            const SizedBox(height: 10),
            TextField(controller: mottoCtrl, decoration: const InputDecoration(hintText: 'شعار الفريق (اختياري)')),
          ],
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('إلغاء')),
          ElevatedButton(
            onPressed: () async {
              try {
                await _api.createSquad(nameCtrl.text, mottoCtrl.text.isNotEmpty ? mottoCtrl.text : null);
                Navigator.pop(ctx);
                _load();
              } catch (e) {
                ScaffoldMessenger.of(ctx).showSnackBar(SnackBar(content: Text('$e'), backgroundColor: AppTheme.danger));
              }
            },
            child: const Text('إنشاء'),
          ),
        ],
      ),
    );
  }

  Future<void> _joinSquad(String id) async {
    try {
      await _api.joinSquad(id);
      _load();
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('انضممت للفريق!'), backgroundColor: AppTheme.xpGreen));
    } catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$e'), backgroundColor: AppTheme.danger));
    }
  }

  Future<void> _leaveSquad() async {
    try {
      await _api.leaveSquad();
      _load();
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('غادرت الفريق')));
    } catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$e'), backgroundColor: AppTheme.danger));
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('الفرق')),
      floatingActionButton: FloatingActionButton(
        backgroundColor: AppTheme.primary,
        onPressed: _showCreateDialog,
        child: const Icon(Icons.add),
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : RefreshIndicator(
              onRefresh: _load,
              child: SingleChildScrollView(
                physics: const AlwaysScrollableScrollPhysics(),
                padding: const EdgeInsets.all(12),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    // My squad
                    if (_mySquad != null) ...[
                      Text('فريقي', style: Theme.of(context).textTheme.titleMedium),
                      const SizedBox(height: 8),
                      Container(
                        width: double.infinity,
                        padding: const EdgeInsets.all(14),
                        decoration: BoxDecoration(
                          color: AppTheme.bgCard,
                          borderRadius: BorderRadius.circular(14),
                          border: Border.all(color: AppTheme.primary.withOpacity(0.4)),
                        ),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Row(
                              children: [
                                const Icon(Icons.shield, color: AppTheme.primary),
                                const SizedBox(width: 8),
                                Expanded(child: Text(_mySquad!['name'] ?? '', style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 16))),
                                TextButton(
                                  onPressed: _leaveSquad,
                                  child: const Text('مغادرة', style: TextStyle(color: AppTheme.danger, fontSize: 12)),
                                ),
                              ],
                            ),
                            if (_mySquad!['motto'] != null)
                              Text(_mySquad!['motto'], style: const TextStyle(color: AppTheme.textSecondary, fontSize: 13)),
                          ],
                        ),
                      ),
                      const SizedBox(height: 20),
                    ],

                    // All squads
                    Text('كل الفرق', style: Theme.of(context).textTheme.titleMedium),
                    const SizedBox(height: 8),
                    if (_squads.isEmpty)
                      const Text('لا توجد فرق', style: TextStyle(color: AppTheme.textSecondary))
                    else
                      ..._squads.map((s) => Card(
                        margin: const EdgeInsets.only(bottom: 8),
                        child: ListTile(
                          leading: const CircleAvatar(
                            backgroundColor: AppTheme.bgSurface,
                            child: Icon(Icons.groups, color: AppTheme.secondary),
                          ),
                          title: Text(s['name'] ?? '', style: const TextStyle(fontWeight: FontWeight.bold)),
                          subtitle: Text(s['motto'] ?? '', style: const TextStyle(fontSize: 12)),
                          trailing: TextButton(
                            onPressed: () => _joinSquad((s['id'] ?? '').toString()),
                            child: const Text('انضم', style: TextStyle(fontSize: 12)),
                          ),
                        ),
                      )),
                  ],
                ),
              ),
            ),
    );
  }
}
