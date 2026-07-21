import 'package:shared_preferences/shared_preferences.dart';

/// تخزين التوكن وبيانات Supabase محليًا — نفس فكرة Session.kt
class Session {
  static late SharedPreferences _sp;

  static Future<void> init() async {
    _sp = await SharedPreferences.getInstance();
  }

  static String? get token => _sp.getString('token');
  static set token(String? v) =>
      v == null ? _sp.remove('token') : _sp.setString('token', v);

  static String? get refreshToken => _sp.getString('refresh');
  static set refreshToken(String? v) =>
      v == null ? _sp.remove('refresh') : _sp.setString('refresh', v);

  static String? get supabaseUrl => _sp.getString('sb_url');
  static set supabaseUrl(String? v) =>
      v == null ? _sp.remove('sb_url') : _sp.setString('sb_url', v);

  static String? get supabaseKey => _sp.getString('sb_key');
  static set supabaseKey(String? v) =>
      v == null ? _sp.remove('sb_key') : _sp.setString('sb_key', v);

  static bool get isLoggedIn => (token ?? '').isNotEmpty;

  static Future<void> logout() async => _sp.clear();
}
