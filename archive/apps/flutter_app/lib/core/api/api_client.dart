import 'package:dio/dio.dart';
import 'package:supabase_flutter/supabase_flutter.dart';

/// All CRM data goes through Flask → PostgREST.
/// Auth JWT comes from Supabase (same as the web frontend).
class ApiClient {
  static const String baseUrl = 'https://al-saeb-crm.online';
  static final ApiClient _instance = ApiClient._internal();
  factory ApiClient() => _instance;

  late final Dio dio;

  ApiClient._internal() {
    dio = Dio(BaseOptions(
      baseUrl: baseUrl,
      connectTimeout: const Duration(seconds: 15),
      receiveTimeout: const Duration(seconds: 15),
      headers: {'Content-Type': 'application/json'},
    ));

    dio.interceptors.add(InterceptorsWrapper(
      onRequest: (options, handler) async {
        final session = Supabase.instance.client.auth.currentSession;
        if (session != null) {
          options.headers['Authorization'] = 'Bearer ${session.accessToken}';
        }
        return handler.next(options);
      },
      onError: (error, handler) async {
        if (error.response?.statusCode == 401) {
          try { await Supabase.instance.client.auth.refreshSession(); } catch (_) {}
        }
        return handler.next(error);
      },
    ));
  }

  // ─── Profile ───
  // Returns: {employee: {...}, active_purchases: [...], pending_quests: int}
  Future<Map<String, dynamic>> getMe() async {
    final resp = await dio.get('/api/me');
    return resp.data;
  }

  // ─── Leads ───
  Future<Map<String, dynamic>> getLeads({String? status, int page = 0, int limit = 50}) async {
    final params = <String, dynamic>{'page': page, 'limit': limit};
    if (status != null) params['status'] = status;
    final resp = await dio.get('/api/leads', queryParameters: params);
    return resp.data;
  }

  Future<Map<String, dynamic>> getLeadDetail(String leadId) async {
    final resp = await dio.get('/api/leads/$leadId');
    return resp.data;
  }

  Future<Map<String, dynamic>> updateLeadStatus(String leadId, String status) async {
    final resp = await dio.patch('/api/leads/$leadId/status', data: {'status': status});
    return resp.data;
  }

  Future<Map<String, dynamic>> addLeadNote(String leadId, String note) async {
    final resp = await dio.post('/api/leads/$leadId/notes', data: {'note': note});
    return resp.data;
  }

  // ─── Actions ───
  Future<Map<String, dynamic>> logCall(String leadId, {String? notes, int duration = 0}) async {
    final resp = await dio.post('/api/actions/call', data: {
      'lead_id': leadId,
      'notes': notes,
      'duration': duration,
    });
    return resp.data;
  }

  Future<Map<String, dynamic>> logMeeting(String leadId, {String? notes, String? location}) async {
    final resp = await dio.post('/api/actions/meeting', data: {
      'lead_id': leadId,
      'notes': notes,
      'location': location,
    });
    return resp.data;
  }

  Future<Map<String, dynamic>> closeDeal(String leadId, {required double value, String? notes}) async {
    final resp = await dio.post('/api/actions/close-deal', data: {
      'lead_id': leadId,
      'deal_value': value,
      'notes': notes,
    });
    return resp.data;
  }

  Future<Map<String, dynamic>> sendWhatsApp(String leadId, String message) async {
    final resp = await dio.post('/api/actions/whatsapp', data: {
      'lead_id': leadId,
      'message': message,
    });
    return resp.data;
  }

  // ─── Gamification ───
  Future<Map<String, dynamic>> getLeaderboard() async {
    final resp = await dio.get('/api/leaderboard');
    return resp.data;
  }

  Future<Map<String, dynamic>> getQuests() async {
    final resp = await dio.get('/api/quests');
    return resp.data;
  }

  Future<Map<String, dynamic>> getStoreItems() async {
    final resp = await dio.get('/api/store');
    return resp.data;
  }

  Future<Map<String, dynamic>> purchaseItem(String itemId) async {
    final resp = await dio.post('/api/store/buy', data: {'item_id': itemId});
    return resp.data;
  }

  Future<Map<String, dynamic>> getBadges() async {
    final resp = await dio.get('/api/badges');
    return resp.data;
  }

  // ─── Admin ───
  Future<Map<String, dynamic>> getAdminStats() async {
    final resp = await dio.get('/api/admin/dashboard/stats');
    return resp.data;
  }

  Future<Map<String, dynamic>> getEmployees() async {
    final resp = await dio.get('/api/admin/employees');
    return resp.data;
  }

  Future<Map<String, dynamic>> getCompetitions({String status = 'active'}) async {
    final resp = await dio.get('/api/competitions', queryParameters: {'status': status});
    return resp.data;
  }

  Future<Map<String, dynamic>> createCompetition(Map<String, dynamic> data) async {
    final resp = await dio.post('/api/competitions', data: data);
    return resp.data;
  }

  Future<Map<String, dynamic>> getTeams() async {
    final resp = await dio.get('/api/teams');
    return resp.data;
  }

  // ─── Activity Feed ───
  Future<Map<String, dynamic>> getActivityFeed({int limit = 30}) async {
    final resp = await dio.get('/api/feed', queryParameters: {'limit': limit});
    return resp.data;
  }

  // ─── Profile ───
  Future<Map<String, dynamic>> updateProfile(Map<String, dynamic> data) async {
    final resp = await dio.patch('/api/me/profile', data: data);
    return resp.data;
  }

  Future<Map<String, dynamic>> getMyStats() async {
    final resp = await dio.get('/api/me/stats');
    return resp.data;
  }

  // ─── Stamina ───
  Future<Map<String, dynamic>> getStamina() async {
    final resp = await dio.get('/api/stamina');
    return resp.data;
  }

  Future<Map<String, dynamic>> regenStamina() async {
    final resp = await dio.post('/api/stamina/regen');
    return resp.data;
  }

  // ─── Break Room ───
  Future<Map<String, dynamic>> drinkCoffee() async {
    final resp = await dio.post('/api/breakroom/coffee');
    return resp.data;
  }

  Future<Map<String, dynamic>> playMinigame(String game, int score) async {
    final resp = await dio.post('/api/breakroom/minigame', data: {'game': game, 'score': score});
    return resp.data;
  }

  // ─── Squads ───
  Future<Map<String, dynamic>> getSquads() async {
    final resp = await dio.get('/api/squads');
    return resp.data;
  }

  Future<Map<String, dynamic>> getMySquad() async {
    final resp = await dio.get('/api/squads/my');
    return resp.data;
  }

  Future<Map<String, dynamic>> createSquad(String name, String? motto) async {
    final resp = await dio.post('/api/squads/create', data: {'name': name, 'motto': motto});
    return resp.data;
  }

  Future<Map<String, dynamic>> joinSquad(String squadId) async {
    final resp = await dio.post('/api/squads/join', data: {'squad_id': squadId});
    return resp.data;
  }

  Future<Map<String, dynamic>> leaveSquad() async {
    final resp = await dio.post('/api/squads/leave');
    return resp.data;
  }

  // ─── Skills ───
  Future<Map<String, dynamic>> getSkills() async {
    final resp = await dio.get('/api/skills');
    return resp.data;
  }

  Future<Map<String, dynamic>> unlockSkill(String skillId) async {
    final resp = await dio.post('/api/skills/unlock', data: {'skill_id': skillId});
    return resp.data;
  }

  // ─── AI Analysis ───
  Future<Map<String, dynamic>> analyzeLeadAI(String leadId) async {
    final resp = await dio.post('/api/leads/$leadId/score-ml');
    return resp.data;
  }

  // ─── Attendance ───
  Future<Map<String, dynamic>> checkIn() async {
    final resp = await dio.post('/api/attendance/checkin');
    return resp.data;
  }

  Future<Map<String, dynamic>> checkOut() async {
    final resp = await dio.post('/api/attendance/checkout');
    return resp.data;
  }

  Future<Map<String, dynamic>> getAttendanceStatus() async {
    final resp = await dio.get('/api/attendance/status');
    return resp.data;
  }

  // ─── Documents ───
  Future<Map<String, dynamic>> getDocuments({String? leadId}) async {
    final params = <String, dynamic>{};
    if (leadId != null) params['lead_id'] = leadId;
    final resp = await dio.get('/api/documents', queryParameters: params);
    return resp.data;
  }

  // ─── Map Milestones ───
  Future<Map<String, dynamic>> getMapMilestones() async {
    final resp = await dio.get('/api/map/milestones');
    return resp.data;
  }

  Future<Map<String, dynamic>> claimMilestone(int index) async {
    final resp = await dio.post('/api/map/claim/$index');
    return resp.data;
  }

  // ─── Seasons ───
  Future<Map<String, dynamic>> getActiveSeason() async {
    final resp = await dio.get('/api/seasons/active');
    return resp.data;
  }

  // ─── Listings ───
  Future<Map<String, dynamic>> getListings({String? status}) async {
    final params = <String, dynamic>{};
    if (status != null) params['status'] = status;
    final resp = await dio.get('/api/listings', queryParameters: params);
    return resp.data;
  }

  // ─── Admin Reports ───
  Future<Map<String, dynamic>> getWeeklyReport() async {
    final resp = await dio.get('/api/admin/reports/weekly');
    return resp.data;
  }
}
