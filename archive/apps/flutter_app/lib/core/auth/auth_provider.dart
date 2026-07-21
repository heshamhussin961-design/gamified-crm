import 'package:flutter/material.dart';
import 'package:supabase_flutter/supabase_flutter.dart';
import '../api/api_client.dart';

/// Auth uses Supabase directly (same as the web frontend).
/// CRM data uses ApiClient (Flask → PostgREST).
class AuthProvider extends ChangeNotifier {
  final _api = ApiClient();
  SupabaseClient get _supabase => Supabase.instance.client;

  bool _isLoading = false;
  bool _isLoggedIn = false;
  Map<String, dynamic>? _user;
  String? _error;
  bool _initialized = false;

  bool get isLoading => _isLoading;
  bool get isLoggedIn => _isLoggedIn;
  bool get initialized => _initialized;
  Map<String, dynamic>? get user => _user;
  String? get error => _error;
  String get role => _user?['role'] ?? 'sales_agent';
  bool get isAdmin => role == 'admin' || role == 'manager';

  // Gamification — /api/me returns {employee: {...}, ...}
  int get totalXp => _user?['total_xp'] ?? 0;
  int get level => _user?['level'] ?? 1;
  int get coins => _user?['syb_coins'] ?? _user?['coins'] ?? 0;
  String get title => _user?['title'] ?? 'مبتدئ';
  String get fullName => _user?['full_name'] ?? '';
  String? get avatarUrl => _user?['avatar_url'];

  /// Called on app start — checks existing Supabase session.
  Future<void> checkAuth() async {
    final session = _supabase.auth.currentSession;
    if (session != null) {
      try {
        final resp = await _api.getMe();
        _user = resp['employee'];
        _isLoggedIn = true;
      } catch (_) {
        await _supabase.auth.signOut();
        _isLoggedIn = false;
      }
    }
    _initialized = true;
    notifyListeners();
  }

  Future<bool> login(String email, String password) async {
    _isLoading = true;
    _error = null;
    notifyListeners();

    try {
      final authResp = await _supabase.auth.signInWithPassword(
        email: email,
        password: password,
      );

      if (authResp.session != null) {
        final me = await _api.getMe();
        _user = me['employee'];
        _isLoggedIn = true;
        _isLoading = false;
        notifyListeners();
        return true;
      } else {
        _error = 'فشل تسجيل الدخول';
      }
    } on AuthException catch (e) {
      _error = e.message;
    } catch (e) {
      _error = 'خطأ في الاتصال بالسيرفر';
    }

    _isLoading = false;
    notifyListeners();
    return false;
  }

  Future<bool> register(String email, String password, String fullName) async {
    _isLoading = true;
    _error = null;
    notifyListeners();

    try {
      final authResp = await _supabase.auth.signUp(
        email: email,
        password: password,
        data: {'full_name': fullName},
      );

      if (authResp.user != null) {
        _isLoading = false;
        notifyListeners();
        return true;
      } else {
        _error = 'فشل إنشاء الحساب';
      }
    } on AuthException catch (e) {
      _error = e.message;
    } catch (e) {
      _error = 'خطأ في الاتصال بالسيرفر';
    }

    _isLoading = false;
    notifyListeners();
    return false;
  }

  Future<void> refreshProfile() async {
    try {
      final me = await _api.getMe();
      _user = me['employee'];
      notifyListeners();
    } catch (_) {}
  }

  Future<void> logout() async {
    await _supabase.auth.signOut();
    _user = null;
    _isLoggedIn = false;
    notifyListeners();
  }
}
