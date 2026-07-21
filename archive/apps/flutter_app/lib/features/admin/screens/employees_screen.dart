import 'package:flutter/material.dart';
import '../../../core/api/api_client.dart';
import '../../../core/theme/app_theme.dart';

class EmployeesScreen extends StatefulWidget {
  const EmployeesScreen({super.key});

  @override
  State<EmployeesScreen> createState() => _EmployeesScreenState();
}

class _EmployeesScreenState extends State<EmployeesScreen> {
  final _api = ApiClient();
  List<dynamic> _employees = [];
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final resp = await _api.getEmployees();
      setState(() {
        // /api/admin/employees → {data: {employees: [...]}}
        _employees = resp['data']?['employees'] ?? resp['employees'] ?? resp['data'] ?? [];
        _loading = false;
      });
    } catch (_) {
      setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('الموظفين')),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : RefreshIndicator(
              onRefresh: _load,
              child: _employees.isEmpty
                  ? const Center(child: Text('لا يوجد موظفين', style: TextStyle(color: AppTheme.textSecondary)))
                  : ListView.builder(
                      padding: const EdgeInsets.all(12),
                      itemCount: _employees.length,
                      itemBuilder: (_, i) => _employeeCard(_employees[i]),
                    ),
            ),
    );
  }

  Widget _employeeCard(dynamic emp) {
    final name = emp['full_name'] ?? emp['name'] ?? '';
    final role = emp['role'] ?? 'sales_agent';
    final xp = emp['total_xp'] ?? 0;
    final level = emp['level'] ?? 1;
    final title = emp['title'] ?? '';
    final calls = emp['total_calls'] ?? 0;
    final deals = emp['total_deals'] ?? 0;
    final meetings = emp['total_meetings'] ?? 0;

    return Card(
      margin: const EdgeInsets.only(bottom: 8),
      child: ExpansionTile(
        leading: CircleAvatar(
          backgroundColor: AppTheme.primary.withOpacity(0.3),
          child: Text(name.isNotEmpty ? name[0] : '?', style: const TextStyle(color: Colors.white)),
        ),
        title: Text(name, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 14)),
        subtitle: Text('$title — المستوى $level • $xp XP',
            style: const TextStyle(color: AppTheme.textSecondary, fontSize: 12)),
        trailing: Container(
          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
          decoration: BoxDecoration(
            color: role == 'admin' ? AppTheme.gold.withOpacity(0.15) : AppTheme.primary.withOpacity(0.15),
            borderRadius: BorderRadius.circular(8),
          ),
          child: Text(role == 'admin' ? 'مدير' : 'مبيعات',
              style: TextStyle(fontSize: 11, color: role == 'admin' ? AppTheme.gold : AppTheme.primary)),
        ),
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 0, 16, 12),
            child: Row(
              mainAxisAlignment: MainAxisAlignment.spaceAround,
              children: [
                _miniStat(Icons.phone, '$calls', 'مكالمات', AppTheme.secondary),
                _miniStat(Icons.calendar_today, '$meetings', 'اجتماعات', AppTheme.primary),
                _miniStat(Icons.handshake, '$deals', 'صفقات', AppTheme.xpGreen),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _miniStat(IconData icon, String value, String label, Color color) {
    return Column(
      children: [
        Icon(icon, size: 18, color: color),
        const SizedBox(height: 2),
        Text(value, style: TextStyle(fontWeight: FontWeight.bold, color: color, fontSize: 14)),
        Text(label, style: const TextStyle(color: AppTheme.textSecondary, fontSize: 11)),
      ],
    );
  }
}
