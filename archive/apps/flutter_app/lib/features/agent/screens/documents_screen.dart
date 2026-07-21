import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';
import '../../../core/api/api_client.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/shimmer_loading.dart';

class DocumentsScreen extends StatefulWidget {
  const DocumentsScreen({super.key});

  @override
  State<DocumentsScreen> createState() => _DocumentsScreenState();
}

class _DocumentsScreenState extends State<DocumentsScreen> {
  final _api = ApiClient();
  List<dynamic> _docs = [];
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final resp = await _api.getDocuments();
      setState(() {
        _docs = resp['data'] ?? resp['documents'] ?? [];
        _loading = false;
      });
    } catch (_) {
      setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('المستندات')),
      body: _loading
          ? const ShimmerList(count: 6, itemHeight: 60)
          : RefreshIndicator(
              onRefresh: _load,
              child: _docs.isEmpty
                  ? const Center(child: Text('لا توجد مستندات', style: TextStyle(color: AppTheme.textSecondary)))
                  : ListView.builder(
                      padding: const EdgeInsets.all(12),
                      itemCount: _docs.length,
                      itemBuilder: (_, i) => _docTile(_docs[i]),
                    ),
            ),
    );
  }

  Widget _docTile(dynamic d) {
    final name = d['file_name'] ?? d['name'] ?? 'مستند';
    final url = d['file_url'] ?? d['url'] ?? '';
    final category = d['category'] ?? '';
    final created = d['created_at'] ?? '';
    final ext = name.split('.').last.toLowerCase();

    IconData icon;
    Color color;
    switch (ext) {
      case 'pdf': icon = Icons.picture_as_pdf; color = Colors.red; break;
      case 'doc': case 'docx': icon = Icons.description; color = Colors.blue; break;
      case 'xls': case 'xlsx': icon = Icons.table_chart; color = Colors.green; break;
      case 'jpg': case 'jpeg': case 'png': icon = Icons.image; color = AppTheme.secondary; break;
      default: icon = Icons.insert_drive_file; color = AppTheme.textSecondary;
    }

    return Card(
      margin: const EdgeInsets.only(bottom: 6),
      child: ListTile(
        leading: CircleAvatar(
          backgroundColor: color.withOpacity(0.15),
          child: Icon(icon, color: color, size: 20),
        ),
        title: Text(name, style: const TextStyle(fontSize: 13), maxLines: 1, overflow: TextOverflow.ellipsis),
        subtitle: Row(
          children: [
            if (category.isNotEmpty) Text(category, style: const TextStyle(fontSize: 11, color: AppTheme.secondary)),
            if (category.isNotEmpty && created.isNotEmpty) const Text(' • ', style: TextStyle(color: AppTheme.textSecondary, fontSize: 11)),
            if (created.isNotEmpty) Text(created.toString().length >= 10 ? created.toString().substring(0, 10) : created,
                style: const TextStyle(fontSize: 11, color: AppTheme.textSecondary)),
          ],
        ),
        trailing: IconButton(
          icon: const Icon(Icons.open_in_new, size: 18, color: AppTheme.secondary),
          onPressed: url.toString().isNotEmpty ? () => _openDoc(url.toString()) : null,
        ),
      ),
    );
  }

  Future<void> _openDoc(String url) async {
    final uri = Uri.parse(url);
    if (await canLaunchUrl(uri)) {
      await launchUrl(uri, mode: LaunchMode.externalApplication);
    }
  }
}
