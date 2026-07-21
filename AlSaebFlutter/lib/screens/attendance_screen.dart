import 'package:flutter/material.dart';
import '../api.dart';

class AttendanceScreen extends StatefulWidget {
  const AttendanceScreen({super.key});
  @override
  State<AttendanceScreen> createState() => _AttendanceScreenState();
}

class _AttendanceScreenState extends State<AttendanceScreen> {
  Map? _status;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final s = await Api.attStatus();
      if (mounted) setState(() => _status = s);
    } catch (_) {
      if (mounted) setState(() => _status = {});
    }
  }

  Future<void> _toggle(bool checkedIn) async {
    setState(() => _busy = true);
    try {
      if (checkedIn) {
        await Api.checkout();
      } else {
        await Api.checkin();
      }
      await _load();
    } catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.toString())));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_status == null) return const Center(child: CircularProgressIndicator());
    final checkedIn = _status!['checked_in'] == true || _status!['is_checked_in'] == true;
    return Center(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(checkedIn ? Icons.work : Icons.work_off,
              size: 90, color: checkedIn ? Colors.green : Colors.grey),
          const SizedBox(height: 16),
          Text(checkedIn ? 'أنت داخل الدوام' : 'خارج الدوام',
              style: const TextStyle(fontSize: 20, fontWeight: FontWeight.bold)),
          const SizedBox(height: 30),
          SizedBox(
            width: 220,
            height: 54,
            child: ElevatedButton(
              onPressed: _busy ? null : () => _toggle(checkedIn),
              style: ElevatedButton.styleFrom(
                backgroundColor: checkedIn ? Colors.red : Colors.green,
                foregroundColor: Colors.white,
              ),
              child: _busy
                  ? const CircularProgressIndicator(color: Colors.white, strokeWidth: 2)
                  : Text(checkedIn ? 'تسجيل خروج' : 'تسجيل حضور', style: const TextStyle(fontSize: 17)),
            ),
          ),
        ],
      ),
    );
  }
}
