import 'package:flutter/material.dart';
import '../api.dart';

class ProjectsScreen extends StatefulWidget {
  const ProjectsScreen({super.key});
  @override
  State<ProjectsScreen> createState() => _ProjectsScreenState();
}

class _ProjectsScreenState extends State<ProjectsScreen> {
  late Future<List> _future;

  @override
  void initState() {
    super.initState();
    _future = Api.offplan();
  }

  Future<void> _refresh() async {
    setState(() => _future = Api.offplan());
    await _future;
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
          final projects = snap.data ?? [];
          if (projects.isEmpty) {
            return ListView(children: const [
              SizedBox(height: 120),
              Center(child: Text('لا توجد مشاريع')),
            ]);
          }
          return ListView.separated(
            padding: const EdgeInsets.all(12),
            itemCount: projects.length,
            separatorBuilder: (_, __) => const SizedBox(height: 10),
            itemBuilder: (context, i) {
              final p = projects[i] as Map;
              final imgs = (p['images'] is List) ? p['images'] as List : [];
              final img = imgs.isNotEmpty ? imgs.first.toString() : null;
              final plan = (p['payment_plan'] is List && (p['payment_plan'] as List).isNotEmpty)
                  ? (p['payment_plan'][0]['plan'] ?? '').toString()
                  : '';
              return Card(
                clipBehavior: Clip.antiAlias,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    if (img != null)
                      Image.network(img, height: 160, width: double.infinity, fit: BoxFit.cover,
                          errorBuilder: (_, __, ___) => const SizedBox(height: 160, child: Icon(Icons.image_not_supported))),
                    Padding(
                      padding: const EdgeInsets.all(12),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(p['name'] ?? '—', style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 16)),
                          const SizedBox(height: 4),
                          if (p['developer'] != null) Text(p['developer'], style: const TextStyle(color: Colors.grey)),
                          if (p['location'] != null) Text(p['location'], style: const TextStyle(color: Colors.grey, fontSize: 13)),
                          const SizedBox(height: 8),
                          Row(children: [
                            if (p['price_from'] != null)
                              Text('من ${p['price_from']} د.إ',
                                  style: const TextStyle(color: Color(0xFFB8860B), fontWeight: FontWeight.bold)),
                            const Spacer(),
                            if (plan.isNotEmpty)
                              Chip(label: Text('خطة: $plan', style: const TextStyle(fontSize: 11)), padding: EdgeInsets.zero),
                          ]),
                        ],
                      ),
                    ),
                  ],
                ),
              );
            },
          );
        },
      ),
    );
  }
}
