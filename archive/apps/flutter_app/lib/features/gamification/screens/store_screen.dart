import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../../../core/api/api_client.dart';
import '../../../core/auth/auth_provider.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/xp_bar.dart';

class StoreScreen extends StatefulWidget {
  const StoreScreen({super.key});

  @override
  State<StoreScreen> createState() => _StoreScreenState();
}

class _StoreScreenState extends State<StoreScreen> {
  final _api = ApiClient();
  List<dynamic> _items = [];
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final resp = await _api.getStoreItems();
      setState(() {
        _items = resp['data'] ?? [];
        _loading = false;
      });
    } catch (_) {
      setState(() => _loading = false);
    }
  }

  Future<void> _purchase(String itemId, int cost) async {
    final auth = context.read<AuthProvider>();
    if (auth.coins < cost) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('رصيدك لا يكفي!'), backgroundColor: AppTheme.danger),
      );
      return;
    }

    final confirm = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: AppTheme.bgCard,
        title: const Text('تأكيد الشراء'),
        content: Text('هل تريد الشراء بـ $cost عملة؟'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('إلغاء')),
          ElevatedButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('شراء')),
        ],
      ),
    );

    if (confirm == true) {
      try {
        await _api.purchaseItem(itemId);
        await auth.refreshProfile();
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
            const SnackBar(content: Text('تم الشراء بنجاح!'), backgroundColor: AppTheme.xpGreen),
          );
        }
      } catch (e) {
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
            SnackBar(content: Text('خطأ: $e'), backgroundColor: AppTheme.danger),
          );
        }
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final auth = context.watch<AuthProvider>();

    return Scaffold(
      appBar: AppBar(
        title: const Text('المتجر'),
        actions: [CoinBadge(coins: auth.coins), const SizedBox(width: 12)],
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : RefreshIndicator(
              onRefresh: _load,
              child: _items.isEmpty
                  ? const Center(child: Text('المتجر فارغ', style: TextStyle(color: AppTheme.textSecondary)))
                  : GridView.builder(
                      padding: const EdgeInsets.all(12),
                      gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
                        crossAxisCount: 2, childAspectRatio: 0.85, crossAxisSpacing: 10, mainAxisSpacing: 10,
                      ),
                      itemCount: _items.length,
                      itemBuilder: (_, i) => _itemCard(_items[i], auth.coins),
                    ),
            ),
    );
  }

  Widget _itemCard(dynamic item, int userCoins) {
    final name = item['name'] ?? item['item_name'] ?? '';
    final desc = item['description'] ?? '';
    final cost = (item['cost'] ?? item['price'] ?? 0).toInt();
    final id = item['id']?.toString() ?? '';
    final canAfford = userCoins >= cost;
    final icon = _itemIcon(item['type'] ?? item['category'] ?? '');

    return Container(
      decoration: BoxDecoration(
        color: AppTheme.bgCard,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: canAfford ? AppTheme.gold.withOpacity(0.3) : AppTheme.bgSurface),
      ),
      child: InkWell(
        onTap: canAfford ? () => _purchase(id, cost) : null,
        borderRadius: BorderRadius.circular(14),
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Icon(icon, size: 36, color: canAfford ? AppTheme.gold : AppTheme.textSecondary),
              const SizedBox(height: 8),
              Text(name, textAlign: TextAlign.center,
                  style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13), maxLines: 2, overflow: TextOverflow.ellipsis),
              if (desc.isNotEmpty) ...[
                const SizedBox(height: 2),
                Text(desc, textAlign: TextAlign.center,
                    style: const TextStyle(color: AppTheme.textSecondary, fontSize: 11), maxLines: 2, overflow: TextOverflow.ellipsis),
              ],
              const SizedBox(height: 8),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                decoration: BoxDecoration(
                  color: canAfford ? AppTheme.gold.withOpacity(0.15) : AppTheme.bgSurface,
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Icon(Icons.monetization_on, size: 14, color: canAfford ? AppTheme.gold : AppTheme.textSecondary),
                    const SizedBox(width: 4),
                    Text('$cost', style: TextStyle(
                      fontWeight: FontWeight.bold, fontSize: 13,
                      color: canAfford ? AppTheme.gold : AppTheme.textSecondary,
                    )),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  IconData _itemIcon(String type) {
    switch (type) {
      case 'avatar': return Icons.face;
      case 'boost': return Icons.bolt;
      case 'theme': return Icons.palette;
      case 'title': return Icons.badge;
      default: return Icons.shopping_bag;
    }
  }
}
