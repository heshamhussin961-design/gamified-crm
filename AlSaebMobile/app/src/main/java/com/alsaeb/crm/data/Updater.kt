package com.alsaeb.crm.data

import android.content.Context
import android.content.Intent
import androidx.core.content.FileProvider
import com.alsaeb.crm.BuildConfig
import com.squareup.moshi.JsonClass
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.Request
import java.io.File

@JsonClass(generateAdapter = true)
data class AppVersionInfo(
    val version_code: Int?,
    val version_name: String?,
    val apk_url: String?,
    val notes: String?,
    val mandatory: Boolean?
)

@JsonClass(generateAdapter = true)
data class AppVersionResp(val data: AppVersionInfo?)

/** فحص وتنزيل وتثبيت تحديثات التطبيق (OTA) لتطبيق مسيّد خارج Google Play. */
object Updater {

    /** يسأل السيرفر: فيه نسخة أحدث؟ يرجّع المعلومات لو أيوة، وإلا null. */
    suspend fun check(): AppVersionInfo? = withContext(Dispatchers.IO) {
        try {
            val req = Request.Builder()
                .url(BuildConfig.BASE_URL + "/api/app/version")
                .header("X-Requested-With", "AlSaebMobile")
                .get().build()
            Network.plainClient.newCall(req).execute().use { resp ->
                val raw = resp.body?.string() ?: return@withContext null
                val info = try {
                    Network.moshi.adapter(AppVersionResp::class.java).fromJson(raw)?.data
                } catch (_: Exception) { null }
                    ?: try { Network.moshi.adapter(AppVersionInfo::class.java).fromJson(raw) } catch (_: Exception) { null }
                val vc = info?.version_code ?: return@withContext null
                if (vc > BuildConfig.VERSION_CODE && !info.apk_url.isNullOrBlank()) info else null
            }
        } catch (e: Exception) { null }
    }

    /** ينزّل ملف الـAPK لمجلد الكاش. يرجّع الملف أو null. */
    suspend fun download(context: Context, apkUrl: String): File? = withContext(Dispatchers.IO) {
        try {
            val full = if (apkUrl.startsWith("http")) apkUrl else BuildConfig.BASE_URL + apkUrl
            val req = Request.Builder().url(full).get().build()
            Network.plainClient.newCall(req).execute().use { resp ->
                if (!resp.isSuccessful) return@withContext null
                val file = File(context.cacheDir, "alsaeb-update.apk")
                if (file.exists()) file.delete()
                resp.body?.byteStream()?.use { input -> file.outputStream().use { out -> input.copyTo(out) } }
                file
            }
        } catch (e: Exception) { null }
    }

    /** يفتح شاشة تثبيت الـAPK. */
    fun install(context: Context, apk: File) {
        val uri = FileProvider.getUriForFile(context, context.packageName + ".fileprovider", apk)
        val intent = Intent(Intent.ACTION_VIEW).apply {
            setDataAndType(uri, "application/vnd.android.package-archive")
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK)
        }
        context.startActivity(intent)
    }
}
