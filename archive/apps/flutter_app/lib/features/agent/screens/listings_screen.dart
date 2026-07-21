import 'package:flutter/material.dart';
import 'package:cached_network_image/cached_network_image.dart';
import '../../../core/api/api_client.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/shimmer_loading.dart';

class ListingsScreen extends StatefulWidget {
  const ListingsScreen({super.key});

  @override
  State<ListingsScreen> createState() => _ListingsScreenState();
}

class _ListingsScreenState extends State<ListingsScreen> {
  final _api = ApiClient();
  List<dynamic> _listings = [];
  bool _loading = true;
  String _filter = 'all';

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final resp = await _api.getListings(status: _filter == 'all' ? null : _filter);
      setState(() {
        _listings = resp['data'] ?? resp['listings'] ?? [];
        _loading = false;
      });
    } catch (_) {
      setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('العقارات'),
        bottom: PreferredSize(
          preferredSize: const Size.fromHeight(40),
          child: SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
            child: Row(
              children: [
                _chip('الكل', 'all'),
                _chip('متاح', 'available'),
                _chip('محجوز', 'reserved'),
                _chip('مباع', 'sold'),
              ],
            ),
          ),
        ),
      ),
      body: _loading
          ? const ShimmerList(count: 5, itemHeight: 120)
          : RefreshIndicator(
              onRefresh: _load,
              child: _listings.isEmpty
                  ? const Center(child: Text('لا توجد عقارات', style: TextStyle(color: AppTheme.textSecondary)))
                  : ListView.builder(
                      padding: const EdgeInsets.all(12),
                      itemCount: _listings.length,
                      itemBuilder: (_, i) => _listingCard(_listings[i]),
                    ),
            ),
    );
  }

  Widget _chip(String label, String value) {
    final selected = _filter == value;
    return Padding(
      padding: const EdgeInsets.only(right: 6),
      child: ChoiceChip(
        label: Text(label, style: TextStyle(fontSize: 12, color: selected ? Colors.white : AppTheme.textSecondary)),
        selected: selected,
        selectedColor: AppTheme.primary,
        backgroundColor: AppTheme.bgCard,
        onSelected: (_) {
          setState(() { _filter = value; _loading = true; });
          _load();
        },
      ),
    );
  }

  Widget _listingCard(dynamic l) {
    final title = l['title'] ?? l['name'] ?? '';
    final type = l['property_type'] ?? l['type'] ?? '';
    final price = l['price'] ?? 0;
    final area = l['area'] ?? l['size'] ?? '';
    final location = l['location'] ?? l['address'] ?? '';
    final status = l['status'] ?? '';
    final images = l['images'] as List? ?? [];
    final imageUrl = images.isNotEmpty ? images[0].toString() : null;

    Color statusColor;
    String statusLabel;
    switch (status) {
      case 'available': statusColor = AppTheme.xpGreen; statusLabel = 'متاح'; break;
      case 'reserved': statusColor = AppTheme.gold; statusLabel = 'محجوز'; break;
      case 'sold': statusColor = AppTheme.danger; statusLabel = 'مباع'; break;
      default: statusColor = AppTheme.textSecondary; statusLabel = status;
    }

    return Card(
      margin: const EdgeInsets.only(bottom: 10),
      clipBehavior: Clip.antiAlias,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // Image
          if (imageUrl != null)
            CachedNetworkImage(
              imageUrl: imageUrl,
              height: 140,
              width: double.infinity,
              fit: BoxFit.cover,
              placeholder: (_, __) => Container(height: 140, color: AppTheme.bgSurface),
              errorWidget: (_, __, ___) => Container(
                height: 140, color: AppTheme.bgSurface,
                child: const Icon(Icons.apartment, size: 40, color: AppTheme.textSecondary),
              ),
            )
          else
            Container(
              height: 100, color: AppTheme.bgSurface,
              child: const Center(child: Icon(Icons.apartment, size: 40, color: AppTheme.textSecondary)),
            ),

          Padding(
            padding: const EdgeInsets.all(12),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Expanded(child: Text(title, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 15))),
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                      decoration: BoxDecoration(color: statusColor.withOpacity(0.15), borderRadius: BorderRadius.circular(8)),
                      child: Text(statusLabel, style: TextStyle(color: statusColor, fontSize: 11, fontWeight: FontWeight.bold)),
                    ),
                  ],
                ),
                const SizedBox(height: 6),
                if (type.isNotEmpty)
                  Text(type, style: const TextStyle(color: AppTheme.secondary, fontSize: 12)),
                if (location.toString().isNotEmpty) ...[
                  const SizedBox(height: 2),
                  Row(
                    children: [
                      const Icon(Icons.location_on, size: 14, color: AppTheme.textSecondary),
                      const SizedBox(width: 4),
                      Expanded(child: Text(location.toString(), style: const TextStyle(color: AppTheme.textSecondary, fontSize: 12))),
                    ],
                  ),
                ],
                const SizedBox(height: 6),
                Row(
                  children: [
                    if (price is num && price > 0) ...[
                      Text('${_formatNum(price)} د.إ', style: const TextStyle(color: AppTheme.gold, fontWeight: FontWeight.bold, fontSize: 14)),
                      const Spacer(),
                    ],
                    if (area.toString().isNotEmpty)
                      Text('$area م²', style: const TextStyle(color: AppTheme.textSecondary, fontSize: 12)),
                  ],
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  String _formatNum(dynamic n) {
    if (n == null) return '0';
    final num val = n is num ? n : num.tryParse(n.toString()) ?? 0;
    if (val >= 1000000) return '${(val / 1000000).toStringAsFixed(1)}M';
    if (val >= 1000) return '${(val / 1000).toStringAsFixed(0)}K';
    return val.toString();
  }
}
