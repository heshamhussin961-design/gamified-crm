package com.alsaeb.crm.data

import android.content.Context

/** تخزين بسيط للتوكن وبيانات Supabase في SharedPreferences */
object Session {
    private const val PREF = "alsaeb_session"
    private lateinit var ctx: Context

    fun init(context: Context) { ctx = context.applicationContext }

    private fun sp() = ctx.getSharedPreferences(PREF, Context.MODE_PRIVATE)

    var token: String?
        get() = sp().getString("token", null)
        set(v) = sp().edit().putString("token", v).apply()

    var refreshToken: String?
        get() = sp().getString("refresh", null)
        set(v) = sp().edit().putString("refresh", v).apply()

    var supabaseUrl: String?
        get() = sp().getString("sb_url", null)
        set(v) = sp().edit().putString("sb_url", v).apply()

    var supabaseKey: String?
        get() = sp().getString("sb_key", null)
        set(v) = sp().edit().putString("sb_key", v).apply()

    val isLoggedIn: Boolean get() = !token.isNullOrBlank()

    fun logout() { sp().edit().clear().apply() }
}
