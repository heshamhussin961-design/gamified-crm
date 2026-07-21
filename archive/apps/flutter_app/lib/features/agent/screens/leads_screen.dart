import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:timeago/timeago.dart' as timeago;
import '../../../core/api/api_client.dart';
import '../../../core/auth/auth_provider.dart';
import '../../../core/theme/app_theme.dart';

class LeadsScreen extends StatefulWidget {
  const LeadsScreen({super.key});

  @override
  State<LeadsScreen> createState() => _LeadsScreenState();
}

class _LeadsScreenState extends State<LeadsScreen> with SingleTickerProviderStateMixin {
  final _api = ApiClient();
  late TabController _tabCtrl;
  List<dynamic> _leads = [];
  List<dynamic> _filteredLeads = [];
  bool _loading = true;
  String? _error;
  String _filter = '';
  String _searchQuery = '';
  final _searchCtrl = TextEditingController();

  static const _statuses = ['all', 'new', 'contacted', 'interested', 'meeting_scheduled', 'negotiation', 'closed_won', 'closed_lost'];
  static const _statusLabels = {
    'all': 'الكل',
    'new': 'جديد',
    'contacted': 'تم التواصل',
    'interested': 'مهتم',
    'meeting_scheduled': 'موعد',
    'negotiation': 'تفاوض',
    'closed_won': 'مكسب',
    'closed_lost': 'خسارة',
  };

  @override
  void initState() {
    super.initState();
    _tabCtrl = TabController(length: _statuses.length, vsync: this);
    _tabCtrl.addListener(() {
      if (!_tabCtrl.indexIsChanging) {
        _filter = _statuses[_tabCtrl.index];
        _loadLeads();
      }
    });
    _loadLeads();
  }

  void _applySearch(String query) {
    _searchQuery = query.toLowerCase();
    setState(() {
      if (_searchQuery.isEmpty) {
        _filteredLeads = _leads;
      } else {
        _filteredLeads = _leads.where((l) {
          final name = (l['name'] ?? l['full_name'] ?? '').toString().toLowerCase();
          final phone = (l['phone'] ?? '').toString().toLowerCase();
          final email = (l['email'] ?? '').toString().toLowerCase();
          return name.contains(_searchQuery) || phone.contains(_searchQuery) || email.contains(_searchQuery);
        }).toList();
      }
    });
  }

  @override
  void dispose() {
    _tabCtrl.dispose();
    _searchCtrl.dispose();
    super.dispose();
  }

  Future<void> _loadLeads() async {
    setState(() => _loading = true);
    try {
      final resp = await _api.getLeads(status: _filter == 'all' ? null : _filter);
      setState(() {
        _leads = resp['data'] ?? [];
        _applySearch(_searchQuery);
        _loading = false;
      });
    } catch (e) {
      setState(() {
        _error = 'فشل تحميل العملاء';
        _loading = false;
      });
    }
  }

  Color _statusColor(String? status) {
    switch (status) {
      case 'new': return AppTheme.secondary;
      case 'contacted': return Colors.blue;
      case 'interested': return AppTheme.gold;
      case 'meeting_scheduled': return AppTheme.primary;
      case 'negotiation': return Colors.orange;
      case 'closed_won': return AppTheme.xpGreen;
      case 'closed_lost': return AppTheme.danger;
      default: return AppTheme.textSecondary;
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('العملاء'),
        actions: [
          IconButton(icon: const Icon(Icons.refresh), onPressed: _loadLeads),
        ],
        bottom: PreferredSize(
          preferredSize: const Size.fromHeight(90),
          child: Column(
            children: [
              Padding(
                padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
                child: TextField(
                  controller: _searchCtrl,
                  onChanged: _applySearch,
                  style: const TextStyle(fontSize: 14),
                  decoration: InputDecoration(
                    hintText: 'بحث بالاسم أو الرقم...',
                    prefixIcon: const Icon(Icons.search, size: 20),
                    suffixIcon: _searchQuery.isNotEmpty
                        ? IconButton(icon: const Icon(Icons.clear, size: 18), onPressed: () {
                            _searchCtrl.clear();
                            _applySearch('');
                          })
                        : null,
                    isDense: true,
                    contentPadding: const EdgeInsets.symmetric(vertical: 8),
                    filled: true,
                    fillColor: AppTheme.bgSurface,
                    border: OutlineInputBorder(borderRadius: BorderRadius.circular(10), borderSide: BorderSide.none),
                  ),
                ),
              ),
              TabBar(
          controller: _tabCtrl,
          isScrollable: true,
          tabAlignment: TabAlignment.start,
          indicatorColor: AppTheme.primary,
          tabs: _statuses.map((s) => Tab(text: _statusLabels[s])).toList(),
        ),
            ],
          ),
        ),
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null
              ? Center(child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text(_error!, style: const TextStyle(color: AppTheme.danger)),
                    const SizedBox(height: 8),
                    ElevatedButton(onPressed: _loadLeads, child: const Text('إعادة المحاولة')),
                  ],
                ))
              : _filteredLeads.isEmpty
                  ? Center(child: Text(
                      _searchQuery.isNotEmpty ? 'لا توجد نتائج للبحث' : 'لا يوجد عملاء',
                      style: const TextStyle(color: AppTheme.textSecondary)))
                  : RefreshIndicator(
                      onRefresh: _loadLeads,
                      child: ListView.builder(
                        padding: const EdgeInsets.all(12),
                        itemCount: _filteredLeads.length,
                        itemBuilder: (ctx, i) => _LeadCard(
                          lead: _filteredLeads[i],
                          statusColor: _statusColor(_filteredLeads[i]['status']),
                          onTap: () => Navigator.pushNamed(ctx, '/lead-detail', arguments: _filteredLeads[i]),
                        ),
                      ),
                    ),
    );
  }
}

class _LeadCard extends StatelessWidget {
  final Map<String, dynamic> lead;
  final Color statusColor;
  final VoidCallback onTap;

  const _LeadCard({required this.lead, required this.statusColor, required this.onTap});

  @override
  Widget build(BuildContext context) {
    final name = lead['name'] ?? lead['full_name'] ?? 'بدون اسم';
    final phone = lead['phone'] ?? '';
    final status = lead['status'] ?? 'new';
    final source = lead['source'] ?? '';
    final updatedAt = lead['updated_at'];

    return Card(
      margin: const EdgeInsets.only(bottom: 8),
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(16),
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Row(
            children: [
              // Status indicator
              Container(
                width: 4, height: 50,
                decoration: BoxDecoration(color: statusColor, borderRadius: BorderRadius.circular(2)),
              ),
              const SizedBox(width: 12),
              // Info
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(name, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 15)),
                    const SizedBox(height: 2),
                    if (phone.isNotEmpty)
                      Text(phone, style: const TextStyle(color: AppTheme.textSecondary, fontSize: 13)),
                    const SizedBox(height: 4),
                    Row(
                      children: [
                        _chip(status, statusColor),
                        if (source.isNotEmpty) ...[
                          const SizedBox(width: 6),
                          _chip(source, AppTheme.textSecondary),
                        ],
                      ],
                    ),
                  ],
                ),
              ),
              // Time
              if (updatedAt != null)
                Text(
                  _timeAgo(updatedAt),
                  style: const TextStyle(color: AppTheme.textSecondary, fontSize: 11),
                ),
              const SizedBox(width: 4),
              const Icon(Icons.chevron_right, color: AppTheme.textSecondary, size: 20),
            ],
          ),
        ),
      ),
    );
  }

  Widget _chip(String text, Color color) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
      decoration: BoxDecoration(
        color: color.withOpacity(0.15),
        borderRadius: BorderRadius.circular(8),
      ),
      child: Text(text, style: TextStyle(color: color, fontSize: 11, fontWeight: FontWeight.w600)),
    );
  }

  String _timeAgo(String dateStr) {
    try {
      final dt = DateTime.parse(dateStr);
      return timeago.format(dt, locale: 'ar');
    } catch (_) {
      return '';
    }
  }
}
