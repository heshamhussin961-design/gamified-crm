import 'package:flutter/material.dart';
import '../../../core/api/api_client.dart';
import '../../../core/theme/app_theme.dart';

class MapScreen extends StatefulWidget {
  const MapScreen({super.key});

  @override
  State<MapScreen> createState() => _MapScreenState();
}

class _MapScreenState extends State<MapScreen> {
  final _api = ApiClient();
  List<dynamic> _milestones = [];
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final resp = await _api.getMapMilestones();
      setState(() {
        _milestones = resp['data'] ?? resp['milestones'] ?? [];
        _loading = false;
      });
    } catch (_) {
      setState(() => _loading = false);
    }
  }

  Future<void> _claim(int idx) async {
    try {
      await _api.claimMilestone(idx);
      await _load();
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('تم استلام المكافأة!'), backgroundColor: AppTheme.xpGreen));
    } catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('$e'), backgroundColor: AppTheme.danger));
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('خريطة الرحلة')),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : RefreshIndicator(
              onRefresh: _load,
              child: _milestones.isEmpty
                  ? const Center(child: Text('لا توجد معالم', style: TextStyle(color: AppTheme.textSecondary)))
                  : ListView.builder(
                      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
                      itemCount: _milestones.length,
                      itemBuilder: (_, i) => _milestoneTile(i, _milestones[i]),
                    ),
            ),
    );
  }

  Widget _milestoneTile(int idx, dynamic m) {
    final name = m['name'] ?? m['title'] ?? 'محطة ${idx + 1}';
    final xpReq = m['xp_required'] ?? 0;
    final reward = m['reward'] ?? m['coins_reward'] ?? 0;
    final reached = m['reached'] == true;
    final claimed = m['claimed'] == true;

    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        // Timeline line + dot
        Column(
          children: [
            Container(
              width: 28, height: 28,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                color: reached ? AppTheme.xpGreen : AppTheme.bgSurface,
                border: Border.all(color: reached ? AppTheme.xpGreen : AppTheme.textSecondary, width: 2),
              ),
              child: Center(
                child: reached
                    ? const Icon(Icons.check, size: 16, color: Colors.white)
                    : Text('${idx + 1}', style: const TextStyle(fontSize: 11, color: AppTheme.textSecondary)),
              ),
            ),
            if (idx < _milestones.length - 1)
              Container(width: 2, height: 50, color: reached ? AppTheme.xpGreen.withOpacity(0.4) : AppTheme.bgSurface),
          ],
        ),
        const SizedBox(width: 12),

        // Content
        Expanded(
          child: Container(
            margin: const EdgeInsets.only(bottom: 12),
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(
              color: AppTheme.bgCard,
              borderRadius: BorderRadius.circular(12),
              border: reached ? Border.all(color: AppTheme.xpGreen.withOpacity(0.3)) : null,
            ),
            child: Row(
              children: [
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(name, style: TextStyle(
                        fontWeight: FontWeight.bold,
                        color: reached ? Colors.white : AppTheme.textSecondary,
                      )),
                      Text('$xpReq XP مطلوب', style: const TextStyle(fontSize: 11, color: AppTheme.textSecondary)),
                      if (reward > 0)
                        Text('مكافأة: $reward عملة', style: const TextStyle(fontSize: 11, color: AppTheme.gold)),
                    ],
                  ),
                ),
                if (reached && !claimed)
                  ElevatedButton(
                    onPressed: () => _claim(idx),
                    style: ElevatedButton.styleFrom(
                      backgroundColor: AppTheme.gold,
                      minimumSize: const Size(60, 30),
                      padding: const EdgeInsets.symmetric(horizontal: 10),
                    ),
                    child: const Text('استلم', style: TextStyle(fontSize: 12)),
                  )
                else if (claimed)
                  const Icon(Icons.check_circle, color: AppTheme.xpGreen, size: 22),
              ],
            ),
          ),
        ),
      ],
    );
  }
}
