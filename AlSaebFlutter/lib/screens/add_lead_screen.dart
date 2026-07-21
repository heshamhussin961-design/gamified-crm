import 'package:flutter/material.dart';
import '../api.dart';

class AddLeadScreen extends StatefulWidget {
  const AddLeadScreen({super.key});
  @override
  State<AddLeadScreen> createState() => _AddLeadScreenState();
}

class _AddLeadScreenState extends State<AddLeadScreen> {
  final _name = TextEditingController();
  final _phone = TextEditingController();
  final _email = TextEditingController();
  final _notes = TextEditingController();
  bool _saving = false;
  String? _error;

  Future<void> _save() async {
    if (_name.text.trim().isEmpty || _phone.text.trim().isEmpty) {
      setState(() => _error = 'الاسم ورقم الهاتف مطلوبان');
      return;
    }
    setState(() { _saving = true; _error = null; });
    try {
      await Api.createLead(_name.text.trim(), _phone.text.trim(),
          email: _email.text.trim(), notes: _notes.text.trim());
      if (!mounted) return;
      Navigator.pop(context, true);
    } catch (e) {
      setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('عميل جديد')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          _field(_name, 'الاسم *', Icons.person_outline),
          const SizedBox(height: 14),
          _field(_phone, 'رقم الهاتف *', Icons.phone_outlined, keyboard: TextInputType.phone),
          const SizedBox(height: 14),
          _field(_email, 'البريد الإلكتروني', Icons.email_outlined, keyboard: TextInputType.emailAddress),
          const SizedBox(height: 14),
          _field(_notes, 'ملاحظات', Icons.notes_outlined, lines: 3),
          if (_error != null) ...[
            const SizedBox(height: 14),
            Text(_error!, style: const TextStyle(color: Colors.red)),
          ],
          const SizedBox(height: 24),
          SizedBox(
            height: 52,
            child: ElevatedButton(
              onPressed: _saving ? null : _save,
              style: ElevatedButton.styleFrom(
                backgroundColor: const Color(0xFFD4AF37),
                foregroundColor: const Color(0xFF0D1126),
              ),
              child: _saving
                  ? const CircularProgressIndicator(strokeWidth: 2)
                  : const Text('حفظ', style: TextStyle(fontSize: 17, fontWeight: FontWeight.bold)),
            ),
          ),
        ],
      ),
    );
  }

  Widget _field(TextEditingController c, String label, IconData icon,
          {TextInputType? keyboard, int lines = 1}) =>
      TextField(
        controller: c,
        keyboardType: keyboard,
        maxLines: lines,
        decoration: InputDecoration(
          labelText: label,
          prefixIcon: Icon(icon),
          border: const OutlineInputBorder(),
        ),
      );
}
