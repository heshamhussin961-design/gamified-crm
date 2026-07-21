import 'package:flutter/material.dart';
import '../../../core/api/api_client.dart';
import '../../../core/theme/app_theme.dart';

class AttendanceScreen extends StatefulWidget {
  const AttendanceScreen({super.key});

  @override
  State<AttendanceScreen> createState() => _AttendanceScreenState();
}

class _AttendanceScreenState extends State<AttendanceScreen> {
  final _api = ApiClient();
  Map<String, dynamic>? _status;
  bool _loading = true;
  bool _acting = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final resp = await _api.getAttendanceStatus();
      setState(() {
        _status = resp['data'] ?? resp;
        _loading = false;
      });
    } catch (_) {
      setState(() => _loading = false);
    }
  }

  Future<void> _checkIn() async {
    setState(() => _acting = true);
    try {
      await _api.checkIn();
      await _load();
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('تم تسجيل الحضور!'), backgroundColor: AppTheme.xpGreen));
    } catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('$e'), backgroundColor: AppTheme.danger));
    }
    setState(() => _acting = false);
  }

  Future<void> _checkOut() async {
    setState(() => _acting = true);
    try {
      await _api.checkOut();
      await _load();
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('تم تسجيل الانصراف')));
    } catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('$e'), backgroundColor: AppTheme.danger));
    }
    setState(() => _acting = false);
  }

  @override
  Widget build(BuildContext context) {
    final isCheckedIn = _status?['checked_in'] == true || _status?['status'] == 'checked_in';
    final checkinTime = _status?['check_in_time'] ?? _status?['checkin_at'] ?? '';
    final todayHours = _status?['hours_today'] ?? _status?['total_hours'] ?? 0;

    return Scaffold(
      appBar: AppBar(title: const Text('الحضور والانصراف')),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : Center(
              child: Padding(
                padding: const EdgeInsets.all(24),
                child: Column(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    Icon(
                      isCheckedIn ? Icons.login : Icons.logout,
                      size: 64,
                      color: isCheckedIn ? AppTheme.xpGreen : AppTheme.textSecondary,
                    ),
                    const SizedBox(height: 16),
                    Text(
                      isCheckedIn ? 'أنت حاضر الآن' : 'لم تسجل الحضور بعد',
                      style: Theme.of(context).textTheme.headlineMedium,
                    ),
                    if (checkinTime.toString().isNotEmpty) ...[
                      const SizedBox(height: 8),
                      Text('وقت الدخول: ${checkinTime.toString().length > 16 ? checkinTime.toString().substring(11, 16) : checkinTime}',
                          style: const TextStyle(color: AppTheme.textSecondary)),
                    ],
                    if (todayHours is num && todayHours > 0) ...[
                      const SizedBox(height: 4),
                      Text('ساعات اليوم: ${todayHours.toStringAsFixed(1)}',
                          style: const TextStyle(color: AppTheme.secondary)),
                    ],
                    const SizedBox(height: 32),
                    SizedBox(
                      width: 200,
                      height: 50,
                      child: ElevatedButton.icon(
                        onPressed: _acting ? null : (isCheckedIn ? _checkOut : _checkIn),
                        icon: Icon(isCheckedIn ? Icons.logout : Icons.login),
                        label: Text(isCheckedIn ? 'تسجيل انصراف' : 'تسجيل حضور'),
                        style: ElevatedButton.styleFrom(
                          backgroundColor: isCheckedIn ? AppTheme.danger : AppTheme.xpGreen,
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ),
    );
  }
}
