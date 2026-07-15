package com.alsaeb.crm.ui

import android.content.Intent
import android.net.Uri
import android.os.Build
import android.provider.Settings
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.*
import androidx.compose.ui.platform.LocalContext
import com.alsaeb.crm.data.AppVersionInfo
import com.alsaeb.crm.data.Updater
import kotlinx.coroutines.launch

/**
 * يفحص وجود تحديث عند فتح التطبيق. لو فيه نسخة أحدث على السيرفر،
 * يعرض دايالوج بزرار «تحديث الآن» ينزّل الـAPK ويفتح شاشة التثبيت.
 */
@Composable
fun AppUpdateChecker() {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    var info by remember { mutableStateOf<AppVersionInfo?>(null) }
    var busy by remember { mutableStateOf(false) }

    LaunchedEffect(Unit) { info = Updater.check() }

    val i = info ?: return
    val mandatory = i.mandatory == true

    AlertDialog(
        onDismissRequest = { if (!mandatory) info = null },
        title = { Text("تحديث متاح 🎉" + (i.version_name?.let { "  (v$it)" } ?: "")) },
        text = { Text(i.notes ?: "فيه نسخة أحدث من التطبيق — حدّث للحصول على آخر المميزات والإصلاحات.") },
        confirmButton = {
            TextButton(enabled = !busy, onClick = {
                scope.launch {
                    // أندرويد 8+: لازم إذن «تثبيت من هذا المصدر» مرة واحدة
                    if (Build.VERSION.SDK_INT >= 26 && !ctx.packageManager.canRequestPackageInstalls()) {
                        ctx.startActivity(
                            Intent(
                                Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                                Uri.parse("package:" + ctx.packageName)
                            ).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                        )
                        return@launch
                    }
                    busy = true
                    val f = Updater.download(ctx, i.apk_url ?: "")
                    busy = false
                    if (f != null) Updater.install(ctx, f)
                }
            }) { Text(if (busy) "جاري التنزيل…" else "تحديث الآن") }
        },
        dismissButton = {
            if (!mandatory) TextButton(onClick = { info = null }) { Text("لاحقاً") }
        }
    )
}
