import 'package:flutter/material.dart';
import '../../../core/api/api_client.dart';
import '../../../core/theme/app_theme.dart';

class StaminaBreakRoomScreen extends StatefulWidget {
  const StaminaBreakRoomScreen({super.key});

  @override
  State<StaminaBreakRoomScreen> createState() => _StaminaBreakRoomScreenState();
}

class _StaminaBreakRoomScreenState extends State<StaminaBreakRoomScreen> {
  final _api = ApiClient();
  int _stamina = 100;
  int _maxStamina = 100;
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final resp = await _api.getStamina();
      final data = resp['data'] ?? resp;
      setState(() {
        _stamina = data['stamina'] ?? data['current_stamina'] ?? 100;
        _maxStamina = data['max_stamina'] ?? 100;
        _loading = false;
      });
    } catch (_) {
      setState(() => _loading = false);
    }
  }

  Future<void> _coffee() async {
    try {
      final resp = await _api.drinkCoffee();
      final data = resp['data'] ?? resp;
      setState(() {
        _stamina = data['stamina'] ?? data['new_stamina'] ?? _stamina;
      });
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('شربت قهوة ☕ — الطاقة زادت!'), backgroundColor: AppTheme.xpGreen),
        );
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('$e'), backgroundColor: AppTheme.danger),
        );
      }
    }
  }

  Future<void> _regen() async {
    try {
      final resp = await _api.regenStamina();
      final data = resp['data'] ?? resp;
      setState(() {
        _stamina = data['stamina'] ?? data['new_stamina'] ?? _stamina;
      });
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('استراحة قصيرة — الطاقة اترجعت!'), backgroundColor: AppTheme.xpGreen),
        );
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('$e'), backgroundColor: AppTheme.danger),
        );
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final pct = _maxStamina > 0 ? (_stamina / _maxStamina).clamp(0.0, 1.0) : 0.0;
    final staminaColor = pct > 0.5 ? AppTheme.xpGreen : pct > 0.2 ? AppTheme.gold : AppTheme.danger;

    return Scaffold(
      appBar: AppBar(title: const Text('غرفة الاستراحة')),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : SingleChildScrollView(
              padding: const EdgeInsets.all(16),
              child: Column(
                children: [
                  // Stamina meter
                  Container(
                    padding: const EdgeInsets.all(20),
                    decoration: BoxDecoration(
                      color: AppTheme.bgCard,
                      borderRadius: BorderRadius.circular(16),
                    ),
                    child: Column(
                      children: [
                        const Icon(Icons.bolt, size: 48, color: AppTheme.gold),
                        const SizedBox(height: 8),
                        Text('الطاقة', style: Theme.of(context).textTheme.titleLarge),
                        const SizedBox(height: 12),
                        Stack(
                          children: [
                            Container(
                              height: 20,
                              decoration: BoxDecoration(
                                color: AppTheme.bgSurface,
                                borderRadius: BorderRadius.circular(10),
                              ),
                            ),
                            FractionallySizedBox(
                              widthFactor: pct,
                              child: Container(
                                height: 20,
                                decoration: BoxDecoration(
                                  gradient: LinearGradient(colors: [staminaColor.withOpacity(0.7), staminaColor]),
                                  borderRadius: BorderRadius.circular(10),
                                ),
                              ),
                            ),
                          ],
                        ),
                        const SizedBox(height: 8),
                        Text('$_stamina / $_maxStamina',
                            style: TextStyle(color: staminaColor, fontWeight: FontWeight.bold, fontSize: 18)),
                      ],
                    ),
                  ),
                  const SizedBox(height: 20),

                  // Actions
                  Text('أنشطة الاستراحة', style: Theme.of(context).textTheme.titleMedium),
                  const SizedBox(height: 12),

                  _breakCard(
                    icon: Icons.coffee,
                    title: 'اشرب قهوة',
                    subtitle: 'ترجع 10 نقاط طاقة',
                    color: Colors.brown,
                    onTap: _coffee,
                  ),
                  _breakCard(
                    icon: Icons.self_improvement,
                    title: 'استراحة قصيرة',
                    subtitle: 'ارتاح شوية وارجع بنشاط',
                    color: AppTheme.secondary,
                    onTap: _regen,
                  ),
                  _breakCard(
                    icon: Icons.sports_basketball,
                    title: 'باسكت بول',
                    subtitle: 'العب والمنافسة مع الزملاء',
                    color: Colors.orange,
                    onTap: () => _playGame('basketball'),
                  ),
                  _breakCard(
                    icon: Icons.gps_fixed,
                    title: 'سهام',
                    subtitle: 'وصّل لأعلى سكور!',
                    color: AppTheme.danger,
                    onTap: () => _playGame('darts'),
                  ),
                ],
              ),
            ),
    );
  }

  Future<void> _playGame(String game) async {
    try {
      final resp = await _api.playMinigame(game, 100);
      final data = resp['data'] ?? resp;
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text('نتيجتك: ${data['score'] ?? 100} — ${data['xp_earned'] != null ? "+${data['xp_earned']} XP" : "ممتاز!"}'),
            backgroundColor: AppTheme.xpGreen,
          ),
        );
      }
      _load();
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('$e'), backgroundColor: AppTheme.danger),
        );
      }
    }
  }

  Widget _breakCard({
    required IconData icon,
    required String title,
    required String subtitle,
    required Color color,
    required VoidCallback onTap,
  }) {
    return Card(
      margin: const EdgeInsets.only(bottom: 8),
      child: ListTile(
        leading: CircleAvatar(
          backgroundColor: color.withOpacity(0.15),
          child: Icon(icon, color: color),
        ),
        title: Text(title, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 14)),
        subtitle: Text(subtitle, style: const TextStyle(fontSize: 12, color: AppTheme.textSecondary)),
        trailing: const Icon(Icons.play_arrow, color: AppTheme.textSecondary),
        onTap: onTap,
      ),
    );
  }
}
