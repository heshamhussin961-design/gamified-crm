import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';
import '../../../core/api/api_client.dart';
import '../../../core/theme/app_theme.dart';
import '../widgets/action_dialogs.dart';

class LeadDetailScreen extends StatefulWidget {
  const LeadDetailScreen({super.key});

  @override
  State<LeadDetailScreen> createState() => _LeadDetailScreenState();
}

class _LeadDetailScreenState extends State<LeadDetailScreen> {
  final _api = ApiClient();
  Map<String, dynamic>? _lead;
  List<dynamic> _notes = [];
  bool _loading = true;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final arg = ModalRoute.of(context)?.settings.arguments;
    if (arg is Map<String, dynamic> && _lead == null) {
      _lead = arg;
      _loadDetail();
    }
  }

  Future<void> _loadDetail() async {
    try {
      final id = _lead?['id']?.toString() ?? '';
      final resp = await _api.getLeadDetail(id);
      setState(() {
        _lead = resp['data'] ?? _lead;
        _notes = resp['data']?['notes'] ?? [];
        _loading = false;
      });
    } catch (_) {
      setState(() => _loading = false);
    }
  }

  Future<void> _changeStatus(String newStatus) async {
    final id = _lead?['id']?.toString() ?? '';
    try {
      await _api.updateLeadStatus(id, newStatus);
      setState(() => _lead?['status'] = newStatus);
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('تم تحديث الحالة')));
    } catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('خطأ: $e'), backgroundColor: AppTheme.danger));
    }
  }

  Future<void> _runAiAnalysis() async {
    final id = _lead?['id']?.toString() ?? '';
    showDialog(
      context: context,
      barrierDismissible: false,
      builder: (_) => const Center(child: CircularProgressIndicator()),
    );
    try {
      final resp = await _api.analyzeLeadAI(id);
      if (mounted) Navigator.pop(context); // dismiss loading
      final data = resp['data'] ?? resp;
      if (mounted) {
        showDialog(
          context: context,
          builder: (ctx) => AlertDialog(
            backgroundColor: AppTheme.bgCard,
            title: const Row(
              children: [
                Icon(Icons.psychology, color: AppTheme.accent),
                SizedBox(width: 8),
                Text('تحليل AI'),
              ],
            ),
            content: SingleChildScrollView(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                mainAxisSize: MainAxisSize.min,
                children: [
                  if (data['lead_score'] != null) _aiRow('التقييم', '${data['lead_score']}/100', AppTheme.gold),
                  if (data['sentiment'] != null) _aiRow('المزاج', data['sentiment'], AppTheme.secondary),
                  if (data['recommended_action'] != null) _aiRow('الإجراء المقترح', data['recommended_action'], AppTheme.xpGreen),
                  if (data['suggestion'] != null) ...[
                    const SizedBox(height: 10),
                    const Text('التوصية:', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13)),
                    const SizedBox(height: 4),
                    Text(data['suggestion'], style: const TextStyle(fontSize: 13, color: AppTheme.textSecondary)),
                  ],
                ],
              ),
            ),
            actions: [TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('حسناً'))],
          ),
        );
      }
    } catch (e) {
      if (mounted) Navigator.pop(context);
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('فشل التحليل: $e'), backgroundColor: AppTheme.danger),
        );
      }
    }
  }

  Widget _aiRow(String label, String value, Color color) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 6),
      child: Row(
        children: [
          Text('$label: ', style: const TextStyle(fontSize: 13, color: AppTheme.textSecondary)),
          Text(value, style: TextStyle(fontSize: 13, fontWeight: FontWeight.bold, color: color)),
        ],
      ),
    );
  }

  void _showXpReward(Map<String, dynamic> resp) {
    final xp = resp['data']?['xp_earned'] ?? resp['xp_earned'] ?? 0;
    final coins = resp['data']?['coins_earned'] ?? resp['coins_earned'] ?? 0;
    if (xp > 0 || coins > 0) {
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(
        content: Text('+$xp XP  +$coins عملات'),
        backgroundColor: AppTheme.xpGreen,
      ));
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_lead == null) return const Scaffold(body: Center(child: CircularProgressIndicator()));

    final name = _lead!['name'] ?? _lead!['full_name'] ?? '';
    final phone = _lead!['phone'] ?? '';
    final email = _lead!['email'] ?? '';
    final status = _lead!['status'] ?? 'new';
    final source = _lead!['source'] ?? '';
    final budget = _lead!['budget'];
    final location = _lead!['preferred_location'] ?? _lead!['location'] ?? '';
    final notes = _lead!['notes'] ?? '';

    return Scaffold(
      appBar: AppBar(
        title: Text(name),
        actions: [
          PopupMenuButton<String>(
            icon: const Icon(Icons.swap_horiz),
            tooltip: 'تغيير الحالة',
            onSelected: _changeStatus,
            itemBuilder: (_) => [
              'new', 'contacted', 'interested', 'meeting_scheduled', 'negotiation', 'closed_won', 'closed_lost',
            ].map((s) => PopupMenuItem(value: s, child: Text(s))).toList(),
          ),
        ],
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : SingleChildScrollView(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  // Contact info card
                  _infoCard([
                    _row(Icons.person, 'الاسم', name),
                    if (phone.isNotEmpty) _rowTappable(Icons.phone, 'الهاتف', phone, () => _callPhone(phone)),
                    if (email.isNotEmpty) _row(Icons.email, 'البريد', email),
                    _row(Icons.flag, 'الحالة', status),
                    if (source.isNotEmpty) _row(Icons.source, 'المصدر', source),
                    if (budget != null) _row(Icons.attach_money, 'الميزانية', '$budget'),
                    if (location.isNotEmpty) _row(Icons.location_on, 'الموقع', location),
                  ]),
                  const SizedBox(height: 16),

                  // Quick actions
                  Text('إجراءات سريعة', style: Theme.of(context).textTheme.titleMedium),
                  const SizedBox(height: 8),
                  Wrap(
                    spacing: 8, runSpacing: 8,
                    children: [
                      _actionChip(Icons.phone, 'تسجيل مكالمة', AppTheme.secondary, () async {
                        final result = await showLogCallDialog(context, _lead!['id'].toString());
                        if (result != null) _showXpReward(result);
                      }),
                      _actionChip(Icons.calendar_today, 'تسجيل اجتماع', AppTheme.primary, () async {
                        final result = await showLogMeetingDialog(context, _lead!['id'].toString());
                        if (result != null) _showXpReward(result);
                      }),
                      _actionChip(Icons.handshake, 'إغلاق صفقة', AppTheme.xpGreen, () async {
                        final result = await showCloseDealDialog(context, _lead!['id'].toString());
                        if (result != null) _showXpReward(result);
                      }),
                      _actionChip(Icons.chat, 'واتساب', Colors.green, () async {
                        final result = await showWhatsAppDialog(context, _lead!['id'].toString());
                        if (result != null) _showXpReward(result);
                      }),
                      _actionChip(Icons.note_add, 'ملاحظة', AppTheme.gold, () async {
                        await showAddNoteDialog(context, _lead!['id'].toString());
                        _loadDetail();
                      }),
                      _actionChip(Icons.psychology, 'تحليل AI', AppTheme.accent, _runAiAnalysis),
                    ],
                  ),
                  const SizedBox(height: 20),

                  // Notes section
                  if (notes.toString().isNotEmpty) ...[
                    Text('ملاحظات العميل', style: Theme.of(context).textTheme.titleMedium),
                    const SizedBox(height: 6),
                    Container(
                      width: double.infinity,
                      padding: const EdgeInsets.all(12),
                      decoration: BoxDecoration(color: AppTheme.bgCard, borderRadius: BorderRadius.circular(12)),
                      child: Text(notes.toString(), style: const TextStyle(fontSize: 14)),
                    ),
                    const SizedBox(height: 16),
                  ],

                  // Activity notes
                  if (_notes.isNotEmpty) ...[
                    Text('سجل الملاحظات', style: Theme.of(context).textTheme.titleMedium),
                    const SizedBox(height: 8),
                    ..._notes.map((n) => _noteCard(n)),
                  ],
                ],
              ),
            ),
    );
  }

  Widget _infoCard(List<Widget> rows) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(color: AppTheme.bgCard, borderRadius: BorderRadius.circular(14)),
      child: Column(children: rows),
    );
  }

  Widget _row(IconData icon, String label, String value) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        children: [
          Icon(icon, size: 18, color: AppTheme.textSecondary),
          const SizedBox(width: 8),
          Text('$label: ', style: const TextStyle(color: AppTheme.textSecondary, fontSize: 13)),
          Expanded(child: Text(value, style: const TextStyle(fontSize: 14))),
        ],
      ),
    );
  }

  Widget _rowTappable(IconData icon, String label, String value, VoidCallback onTap) {
    return InkWell(
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 4),
        child: Row(
          children: [
            Icon(icon, size: 18, color: AppTheme.secondary),
            const SizedBox(width: 8),
            Text('$label: ', style: const TextStyle(color: AppTheme.textSecondary, fontSize: 13)),
            Expanded(child: Text(value, style: const TextStyle(fontSize: 14, color: AppTheme.secondary))),
          ],
        ),
      ),
    );
  }

  Widget _actionChip(IconData icon, String label, Color color, VoidCallback onTap) {
    return ActionChip(
      avatar: Icon(icon, size: 18, color: color),
      label: Text(label, style: TextStyle(color: color, fontSize: 13)),
      backgroundColor: color.withOpacity(0.1),
      side: BorderSide(color: color.withOpacity(0.3)),
      onPressed: onTap,
    );
  }

  Widget _noteCard(dynamic note) {
    return Container(
      width: double.infinity,
      margin: const EdgeInsets.only(bottom: 8),
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(color: AppTheme.bgSurface, borderRadius: BorderRadius.circular(10)),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(note['note'] ?? note['content'] ?? '', style: const TextStyle(fontSize: 13)),
          const SizedBox(height: 4),
          Text(note['created_at'] ?? '', style: const TextStyle(color: AppTheme.textSecondary, fontSize: 11)),
        ],
      ),
    );
  }

  void _callPhone(String phone) async {
    final uri = Uri(scheme: 'tel', path: phone);
    if (await canLaunchUrl(uri)) await launchUrl(uri);
  }
}
