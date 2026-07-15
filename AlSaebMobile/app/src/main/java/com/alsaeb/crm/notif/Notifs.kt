package com.alsaeb.crm.notif

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.pm.PackageManager
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import com.alsaeb.crm.R
import com.alsaeb.crm.data.Repo
import com.alsaeb.crm.data.Session
import kotlinx.coroutines.delay

/** إشعارات بصوت — polling على /api/my/notifications طول ما التطبيق شغّال */
object Notifs {
    private const val CHANNEL_ID = "alsaeb_leads"
    private var lastSeen: String? = null
    private var primed = false
    private var nextId = 2000

    fun ensureChannel(ctx: Context) {
        val mgr = ctx.getSystemService(NotificationManager::class.java) ?: return
        if (mgr.getNotificationChannel(CHANNEL_ID) == null) {
            val ch = NotificationChannel(CHANNEL_ID, "إشعارات الليدز", NotificationManager.IMPORTANCE_HIGH).apply {
                description = "تنبيه بصوت عند تعيين ليد جديد"
                enableVibration(true)
                enableLights(true)
            }
            mgr.createNotificationChannel(ch)
        }
    }

    /** عرض إشعار قادم من FCM (Push) */
    fun display(ctx: Context, title: String, body: String) { ensureChannel(ctx); show(ctx, title, body) }

    private fun show(ctx: Context, title: String, body: String) {
        if (ContextCompat.checkSelfPermission(ctx, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED &&
            android.os.Build.VERSION.SDK_INT >= 33
        ) return
        val launch = ctx.packageManager.getLaunchIntentForPackage(ctx.packageName)
        val pi = PendingIntent.getActivity(
            ctx, 0, launch,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
        val n = NotificationCompat.Builder(ctx, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_notif)
            .setContentTitle(title)
            .setContentText(body)
            .setStyle(NotificationCompat.BigTextStyle().bigText(body))
            .setAutoCancel(true)
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setDefaults(NotificationCompat.DEFAULT_ALL)   // صوت + اهتزاز + لمبة
            .setContentIntent(pi)
            .build()
        try { NotificationManagerCompat.from(ctx).notify(nextId++, n) } catch (_: Exception) {}
    }

    suspend fun pollLoop(ctx: Context) {
        ensureChannel(ctx)
        while (true) {
            if (Session.isLoggedIn) {
                Repo.notifications(if (primed) lastSeen else null).onSuccess { d ->
                    if (primed) {
                        d.events?.asReversed()?.forEach { ev ->
                            show(ctx, ((ev.icon ?: "📋") + " " + (ev.title ?: "إشعار جديد")).trim(), ev.message ?: "")
                        }
                    }
                    lastSeen = d.server_time ?: lastSeen
                    primed = true
                }
            }
            delay(20_000)
        }
    }
}
