import 'dart:convert';
import 'package:http/http.dart' as http;
import 'session.dart';

/// عنوان الباك-إند — نفس al-saeb-crm.online
const String baseUrl = 'https://al-saeb-crm.online';

class ApiException implements Exception {
  final String message;
  ApiException(this.message);
  @override
  String toString() => message;
}

class Api {
  static final _headers = {
    'X-Requested-With': 'AlSaebMobile',
    'Accept': 'application/json',
    'Content-Type': 'application/json; charset=utf-8',
  };

  static Map<String, String> _authHeaders() {
    final h = Map<String, String>.from(_headers);
    final t = Session.token;
    if (t != null && t.isNotEmpty) h['Authorization'] = 'Bearer $t';
    return h;
  }

  // ---------- config: يجيب رابط ومفتاح Supabase ----------
  static Future<void> loadConfig() async {
    final r = await http.get(Uri.parse('$baseUrl/api/config'), headers: _headers);
    if (r.statusCode != 200) throw ApiException('تعذّر الاتصال بالخادم');
    final j = jsonDecode(r.body);
    // /api/config قد يرجّع داخل data أو مباشرة
    final d = j['data'] ?? j;
    Session.supabaseUrl = d['supabase_url'];
    Session.supabaseKey = d['supabase_anon_key'];
  }

  // ---------- login عبر Supabase ----------
  static Future<void> login(String email, String password) async {
    if (Session.supabaseUrl == null) await loadConfig();
    final url = Session.supabaseUrl!;
    final key = Session.supabaseKey!;
    final r = await http.post(
      Uri.parse('$url/auth/v1/token?grant_type=password'),
      headers: {'apikey': key, 'Content-Type': 'application/json'},
      body: jsonEncode({'email': email, 'password': password}),
    );
    final j = jsonDecode(r.body);
    if (r.statusCode != 200 || j['access_token'] == null) {
      throw ApiException(j['error_description'] ?? j['msg'] ?? 'بيانات الدخول غير صحيحة');
    }
    Session.token = j['access_token'];
    Session.refreshToken = j['refresh_token'];
  }

  // ---------- تجديد التوكن عند انتهائه ----------
  static Future<bool> _refresh() async {
    final url = Session.supabaseUrl;
    final key = Session.supabaseKey;
    final rt = Session.refreshToken;
    if (url == null || key == null || rt == null) return false;
    try {
      final r = await http.post(
        Uri.parse('$url/auth/v1/token?grant_type=refresh_token'),
        headers: {'apikey': key, 'Content-Type': 'application/json'},
        body: jsonEncode({'refresh_token': rt}),
      );
      final j = jsonDecode(r.body);
      if (j['access_token'] == null) return false;
      Session.token = j['access_token'];
      Session.refreshToken = j['refresh_token'] ?? rt;
      return true;
    } catch (_) {
      return false;
    }
  }

  // ---------- نداء GET عام مع إعادة محاولة عند 401 ----------
  static Future<dynamic> _get(String path) async {
    var r = await http.get(Uri.parse('$baseUrl$path'), headers: _authHeaders());
    if (r.statusCode == 401 && await _refresh()) {
      r = await http.get(Uri.parse('$baseUrl$path'), headers: _authHeaders());
    }
    if (r.statusCode != 200) throw ApiException('خطأ في الخادم (${r.statusCode})');
    return jsonDecode(r.body);
  }

  static Future<dynamic> _post(String path, Map body) async {
    var r = await http.post(Uri.parse('$baseUrl$path'),
        headers: _authHeaders(), body: jsonEncode(body));
    if (r.statusCode == 401 && await _refresh()) {
      r = await http.post(Uri.parse('$baseUrl$path'),
          headers: _authHeaders(), body: jsonEncode(body));
    }
    if (r.statusCode >= 300) throw ApiException('خطأ في الخادم (${r.statusCode})');
    return jsonDecode(r.body);
  }

  // ---------- endpoints ----------
  static Future<Map> me() async => (await _get('/api/me'))['employee'] ?? {};

  static Future<List> leads({int perPage = 50}) async {
    final j = await _get('/api/leads?per_page=$perPage');
    return (j['data']?['leads'] ?? j['leads'] ?? []) as List;
  }

  static Future<List> offplan() async {
    final j = await _get('/api/offplan');
    return (j['data']?['projects'] ?? j['projects'] ?? j['data'] ?? []) as List;
  }

  static Future<List> notes(String leadId) async {
    final j = await _get('/api/leads/$leadId/notes');
    return (j['data']?['notes'] ?? j['notes'] ?? []) as List;
  }

  static Future<void> addNote(String leadId, String text) async =>
      _post('/api/leads/$leadId/notes', {'note': text});

  static Future<void> setStatus(String leadId, String status) async =>
      _post('/api/leads/$leadId/status', {'status': status});

  static Future<void> logCall(String leadId, [String outcome = 'answered']) async =>
      _post('/api/actions/call', {'lead_id': leadId, 'outcome': outcome});

  static Future<void> logWhatsapp(String leadId) async =>
      _post('/api/actions/whatsapp', {'lead_id': leadId});

  // ---------- attendance ----------
  static Future<Map> attStatus() async {
    final j = await _get('/api/attendance/status');
    return (j['data'] ?? j) as Map;
  }

  static Future<void> checkin() async =>
      _post('/api/attendance/checkin', {});

  static Future<void> checkout() async =>
      _post('/api/attendance/checkout', {});

  // ---------- quests / tasks ----------
  static Future<List> quests({String status = 'pending'}) async {
    final j = await _get('/api/quests?status=$status');
    return (j['quests'] ?? j['data']?['quests'] ?? []) as List;
  }

  static Future<void> completeQuest(String id) async =>
      _post('/api/quests/$id/complete', {});

  // ---------- notifications ----------
  static Future<List> notifications({int limit = 20}) async {
    final j = await _get('/api/my/notifications?limit=$limit');
    return (j['data']?['notifications'] ?? j['notifications'] ?? []) as List;
  }

  // ---------- create lead ----------
  static Future<void> createLead(String name, String phone, {String? email, String? notes}) async =>
      _post('/api/leads', {
        'name': name,
        'phone': phone,
        if (email != null && email.isNotEmpty) 'email': email,
        'source': 'mobile',
        if (notes != null && notes.isNotEmpty) 'notes': notes,
      });

  // ---------- partnerships ----------
  static Future<Map> ptMy() async {
    final j = await _get('/api/partnerships/my');
    return (j['data'] ?? j) as Map;
  }

  static Future<List> ptColleagues() async {
    final j = await _get('/api/partnerships/colleagues');
    return (j['data']?['colleagues'] ?? j['colleagues'] ?? []) as List;
  }

  static Future<void> ptInvite(String partnerId, double myShare, double partnerShare, bool shareAll) async =>
      _post('/api/partnerships/invite', {
        'partner_id': partnerId,
        'requester_share': myShare,
        'partner_share': partnerShare,
        'share_all': shareAll,
      });

  static Future<void> ptAccept(String id) async => _post('/api/partnerships/$id/accept', {});
  static Future<void> ptReject(String id) async => _post('/api/partnerships/$id/reject', {});
  static Future<void> ptEnd(String id) async => _post('/api/partnerships/$id/end', {});
  static Future<void> ptShareLead(String leadId) async =>
      _post('/api/partnerships/share-lead', {'lead_id': leadId});

  // ---------- my commissions ----------
  static Future<Map> commissions() async {
    final j = await _get('/api/me/commissions');
    return (j['data'] ?? j) as Map;
  }
}

/// حالات الليد — نفس STATUSES في التطبيق الأصلي
const leadStatuses = <String, String>{
  'new': 'جديد',
  'contacted': 'تم التواصل',
  'interested': 'مهتم',
  'meeting_set': 'موعد محدد',
  'negotiation': 'تفاوض',
  'closed_won': 'فاز',
  'closed_lost': 'خسارة',
  'no_answer': 'لم يرد',
};
