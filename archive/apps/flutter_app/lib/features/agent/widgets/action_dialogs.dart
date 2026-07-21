import 'package:flutter/material.dart';
import '../../../core/api/api_client.dart';
import '../../../core/theme/app_theme.dart';

final _api = ApiClient();

// ─── Log Call ───
Future<Map<String, dynamic>?> showLogCallDialog(BuildContext context, String leadId) async {
  final notesCtrl = TextEditingController();
  final durationCtrl = TextEditingController(text: '5');

  return showDialog<Map<String, dynamic>>(
    context: context,
    builder: (ctx) => AlertDialog(
      backgroundColor: AppTheme.bgCard,
      title: const Text('تسجيل مكالمة'),
      content: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          TextField(
            controller: durationCtrl,
            keyboardType: TextInputType.number,
            decoration: const InputDecoration(hintText: 'المدة (دقائق)', prefixIcon: Icon(Icons.timer)),
          ),
          const SizedBox(height: 10),
          TextField(
            controller: notesCtrl,
            maxLines: 3,
            decoration: const InputDecoration(hintText: 'ملاحظات...', prefixIcon: Icon(Icons.notes)),
          ),
        ],
      ),
      actions: [
        TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('إلغاء')),
        ElevatedButton(
          onPressed: () async {
            try {
              final resp = await _api.logCall(leadId,
                  notes: notesCtrl.text, duration: int.tryParse(durationCtrl.text) ?? 0);
              Navigator.pop(ctx, resp);
            } catch (e) {
              ScaffoldMessenger.of(ctx).showSnackBar(SnackBar(content: Text('خطأ: $e'), backgroundColor: AppTheme.danger));
            }
          },
          child: const Text('تسجيل'),
        ),
      ],
    ),
  );
}

// ─── Log Meeting ───
Future<Map<String, dynamic>?> showLogMeetingDialog(BuildContext context, String leadId) async {
  final notesCtrl = TextEditingController();
  final locationCtrl = TextEditingController();

  return showDialog<Map<String, dynamic>>(
    context: context,
    builder: (ctx) => AlertDialog(
      backgroundColor: AppTheme.bgCard,
      title: const Text('تسجيل اجتماع'),
      content: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          TextField(
            controller: locationCtrl,
            decoration: const InputDecoration(hintText: 'المكان', prefixIcon: Icon(Icons.location_on)),
          ),
          const SizedBox(height: 10),
          TextField(
            controller: notesCtrl,
            maxLines: 3,
            decoration: const InputDecoration(hintText: 'ملاحظات...', prefixIcon: Icon(Icons.notes)),
          ),
        ],
      ),
      actions: [
        TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('إلغاء')),
        ElevatedButton(
          onPressed: () async {
            try {
              final resp = await _api.logMeeting(leadId, notes: notesCtrl.text, location: locationCtrl.text);
              Navigator.pop(ctx, resp);
            } catch (e) {
              ScaffoldMessenger.of(ctx).showSnackBar(SnackBar(content: Text('خطأ: $e'), backgroundColor: AppTheme.danger));
            }
          },
          child: const Text('تسجيل'),
        ),
      ],
    ),
  );
}

// ─── Close Deal ───
Future<Map<String, dynamic>?> showCloseDealDialog(BuildContext context, String leadId) async {
  final valueCtrl = TextEditingController();
  final notesCtrl = TextEditingController();

  return showDialog<Map<String, dynamic>>(
    context: context,
    builder: (ctx) => AlertDialog(
      backgroundColor: AppTheme.bgCard,
      title: const Text('إغلاق صفقة'),
      content: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          TextField(
            controller: valueCtrl,
            keyboardType: TextInputType.number,
            decoration: const InputDecoration(hintText: 'قيمة الصفقة', prefixIcon: Icon(Icons.attach_money)),
          ),
          const SizedBox(height: 10),
          TextField(
            controller: notesCtrl,
            maxLines: 3,
            decoration: const InputDecoration(hintText: 'ملاحظات...', prefixIcon: Icon(Icons.notes)),
          ),
        ],
      ),
      actions: [
        TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('إلغاء')),
        ElevatedButton(
          style: ElevatedButton.styleFrom(backgroundColor: AppTheme.xpGreen),
          onPressed: () async {
            try {
              final resp = await _api.closeDeal(leadId,
                  value: double.tryParse(valueCtrl.text) ?? 0, notes: notesCtrl.text);
              Navigator.pop(ctx, resp);
            } catch (e) {
              ScaffoldMessenger.of(ctx).showSnackBar(SnackBar(content: Text('خطأ: $e'), backgroundColor: AppTheme.danger));
            }
          },
          child: const Text('إغلاق الصفقة'),
        ),
      ],
    ),
  );
}

// ─── WhatsApp ───
Future<Map<String, dynamic>?> showWhatsAppDialog(BuildContext context, String leadId) async {
  final msgCtrl = TextEditingController();

  return showDialog<Map<String, dynamic>>(
    context: context,
    builder: (ctx) => AlertDialog(
      backgroundColor: AppTheme.bgCard,
      title: const Text('إرسال واتساب'),
      content: TextField(
        controller: msgCtrl,
        maxLines: 4,
        decoration: const InputDecoration(hintText: 'نص الرسالة...', prefixIcon: Icon(Icons.chat)),
      ),
      actions: [
        TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('إلغاء')),
        ElevatedButton(
          style: ElevatedButton.styleFrom(backgroundColor: Colors.green),
          onPressed: () async {
            try {
              final resp = await _api.sendWhatsApp(leadId, msgCtrl.text);
              Navigator.pop(ctx, resp);
            } catch (e) {
              ScaffoldMessenger.of(ctx).showSnackBar(SnackBar(content: Text('خطأ: $e'), backgroundColor: AppTheme.danger));
            }
          },
          child: const Text('إرسال'),
        ),
      ],
    ),
  );
}

// ─── Add Note ───
Future<void> showAddNoteDialog(BuildContext context, String leadId) async {
  final noteCtrl = TextEditingController();

  return showDialog(
    context: context,
    builder: (ctx) => AlertDialog(
      backgroundColor: AppTheme.bgCard,
      title: const Text('إضافة ملاحظة'),
      content: TextField(
        controller: noteCtrl,
        maxLines: 4,
        decoration: const InputDecoration(hintText: 'اكتب ملاحظتك...'),
      ),
      actions: [
        TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('إلغاء')),
        ElevatedButton(
          onPressed: () async {
            try {
              await _api.addLeadNote(leadId, noteCtrl.text);
              Navigator.pop(ctx);
              ScaffoldMessenger.of(ctx).showSnackBar(
                const SnackBar(content: Text('تم إضافة الملاحظة'), backgroundColor: AppTheme.xpGreen),
              );
            } catch (e) {
              ScaffoldMessenger.of(ctx).showSnackBar(SnackBar(content: Text('خطأ: $e'), backgroundColor: AppTheme.danger));
            }
          },
          child: const Text('إضافة'),
        ),
      ],
    ),
  );
}
