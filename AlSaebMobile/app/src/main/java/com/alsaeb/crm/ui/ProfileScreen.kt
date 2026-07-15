package com.alsaeb.crm.ui

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import android.util.Base64
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.PhotoCamera
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import com.alsaeb.crm.data.Repo
import com.alsaeb.crm.ui.theme.Gold
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.ByteArrayOutputStream

@Composable
fun ProfileScreen() {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val snackbar = remember { SnackbarHostState() }

    var name by remember { mutableStateOf("") }
    var email by remember { mutableStateOf("") }
    var avatarUrl by remember { mutableStateOf<String?>(null) }
    var newAvatar by remember { mutableStateOf<String?>(null) }     // data URL
    var newAvatarBitmap by remember { mutableStateOf<Bitmap?>(null) }
    var pw by remember { mutableStateOf("") }
    var pw2 by remember { mutableStateOf("") }
    var loading by remember { mutableStateOf(true) }
    var saving by remember { mutableStateOf(false) }
    var deals by remember { mutableStateOf(0) }
    var level by remember { mutableStateOf(1) }
    var leadsCount by remember { mutableStateOf(0) }
    var attToday by remember { mutableStateOf<String?>(null) }
    var comm by remember { mutableStateOf<com.alsaeb.crm.data.MeCommissions?>(null) }

    LaunchedEffect(Unit) {
        Repo.me().onSuccess {
            name = it.full_name ?: ""; email = it.email ?: ""; avatarUrl = it.avatar_url
            deals = it.total_deals ?: 0; level = it.level ?: 1
        }
        Repo.leads().onSuccess { leadsCount = it.size }
        Repo.attStatus().onSuccess { attToday = it.status }
        Repo.meCommissions().onSuccess { comm = it }
        loading = false
    }

    val picker = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri: Uri? ->
        if (uri == null) return@rememberLauncherForActivityResult
        scope.launch {
            val (data, bmp) = withContext(Dispatchers.IO) { toDataUrl(ctx, uri) }
            if (data != null) { newAvatar = data; newAvatarBitmap = bmp }
        }
    }

    Scaffold(snackbarHost = { SnackbarHost(snackbar) }) { pad ->
        if (loading) {
            Box(Modifier.fillMaxSize().padding(pad), Alignment.Center) { CircularProgressIndicator() }
            return@Scaffold
        }
        Column(
            Modifier.fillMaxSize().padding(pad).padding(20.dp).verticalScroll(rememberScrollState()),
            horizontalAlignment = Alignment.CenterHorizontally
        ) {
            Text("حسابي", fontSize = 22.sp, fontWeight = FontWeight.ExtraBold, color = Gold)
            Spacer(Modifier.height(18.dp))

            Box(contentAlignment = Alignment.BottomEnd) {
                val mod = Modifier.size(110.dp).clip(CircleShape).clickable { picker.launch("image/*") }
                when {
                    newAvatarBitmap != null -> Image(newAvatarBitmap!!.asImageBitmap(), null, mod, contentScale = ContentScale.Crop)
                    !avatarUrl.isNullOrBlank() -> AsyncImage(avatarUrl, null, mod, contentScale = ContentScale.Crop)
                    else -> Box(mod.then(Modifier), Alignment.Center) {
                        Surface(Modifier.matchParentSize(), shape = CircleShape, color = Gold) {}
                        Text((name.firstOrNull() ?: 'A').uppercase(), color = androidx.compose.ui.graphics.Color.White, fontSize = 40.sp, fontWeight = FontWeight.Bold)
                    }
                }
                Surface(shape = CircleShape, color = MaterialTheme.colorScheme.primary, modifier = Modifier.size(34.dp)) {
                    Box(Modifier.fillMaxSize(), Alignment.Center) { Icon(Icons.Filled.PhotoCamera, null, tint = androidx.compose.ui.graphics.Color.White, modifier = Modifier.size(18.dp)) }
                }
            }
            Spacer(Modifier.height(8.dp))
            Text(email, color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.6f), fontSize = 13.sp)

            Spacer(Modifier.height(16.dp))
            Row(Modifier.fillMaxWidth()) {
                StatBox("ليدزي", leadsCount.toString(), Modifier.weight(1f))
                StatBox("صفقاتي", deals.toString(), Modifier.weight(1f))
                StatBox("مستوى", "Lv $level", Modifier.weight(1f))
            }
            Spacer(Modifier.height(10.dp))
            val attTxt = when (attToday) { "checked_in" -> "🟢 حاضر"; "checked_out" -> "✅ منصرف"; else -> "⚪ لم تسجّل حضور" }
            Card(Modifier.fillMaxWidth(), shape = RoundedCornerShape(12.dp)) {
                Column(Modifier.padding(14.dp)) {
                    Text("حضوري النهاردة: $attTxt", fontSize = 13.sp)
                    comm?.let { c ->
                        Spacer(Modifier.height(6.dp))
                        Text("عمولاتي: صفقاتي " + fmtNum(c.my_deals) + " + كشريك " + fmtNum(c.as_partner) + " = " + fmtNum(c.total) + " AED",
                            fontSize = 13.sp, fontWeight = FontWeight.Bold, color = Gold)
                    }
                }
            }

            Spacer(Modifier.height(22.dp))
            OutlinedTextField(name, { name = it }, label = { Text("الاسم") }, singleLine = true, modifier = Modifier.fillMaxWidth())
            Spacer(Modifier.height(14.dp))
            OutlinedTextField(pw, { pw = it }, label = { Text("كلمة سر جديدة (اختياري)") }, singleLine = true, visualTransformation = PasswordVisualTransformation(), modifier = Modifier.fillMaxWidth())
            Spacer(Modifier.height(10.dp))
            OutlinedTextField(pw2, { pw2 = it }, label = { Text("تأكيد كلمة السر") }, singleLine = true, visualTransformation = PasswordVisualTransformation(), modifier = Modifier.fillMaxWidth())

            Spacer(Modifier.height(24.dp))
            Button(
                onClick = {
                    if (pw.isNotBlank() && (pw.length < 6 || pw != pw2)) {
                        scope.launch { snackbar.showSnackbar(if (pw.length < 6) "كلمة السر 6 أحرف على الأقل" else "كلمتا السر غير متطابقتين") }
                        return@Button
                    }
                    saving = true
                    scope.launch {
                        val r = Repo.updateProfile(
                            name = name.trim().ifBlank { null },
                            avatar = newAvatar,
                            password = pw.ifBlank { null }
                        )
                        saving = false
                        r.onSuccess {
                            snackbar.showSnackbar("تم حفظ بياناتك ✅")
                            if (newAvatar != null) { avatarUrl = newAvatar }
                            pw = ""; pw2 = ""
                        }.onFailure { snackbar.showSnackbar(it.message ?: "فشل الحفظ") }
                    }
                },
                enabled = !saving,
                modifier = Modifier.fillMaxWidth().height(50.dp)
            ) {
                if (saving) CircularProgressIndicator(Modifier.size(20.dp), color = MaterialTheme.colorScheme.onPrimary, strokeWidth = 2.dp)
                else Text("حفظ", fontWeight = FontWeight.Bold)
            }

            Spacer(Modifier.height(12.dp))
            TextButton(onClick = {
                com.alsaeb.crm.data.Session.logout()
                (ctx as? android.app.Activity)?.recreate()
            }) { Text("تسجيل الخروج", color = MaterialTheme.colorScheme.error) }
        }
    }
}

@Composable
private fun StatBox(label: String, value: String, modifier: Modifier = Modifier) {
    Card(modifier.padding(3.dp), shape = RoundedCornerShape(12.dp)) {
        Column(Modifier.padding(12.dp), horizontalAlignment = Alignment.CenterHorizontally) {
            Text(value, fontWeight = FontWeight.ExtraBold, fontSize = 18.sp)
            Text(label, fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.6f))
        }
    }
}

private fun fmtNum(d: Double?): String = ((d ?: 0.0).toLong()).toString()

/** يحوّل الصورة لـ data URL مضغوطة < 400KB */
private fun toDataUrl(ctx: android.content.Context, uri: Uri): Pair<String?, Bitmap?> {
    return try {
        val input = ctx.contentResolver.openInputStream(uri) ?: return null to null
        val original = BitmapFactory.decodeStream(input); input.close()
        if (original == null) return null to null
        val max = 256
        val scale = minOf(1f, max.toFloat() / maxOf(original.width, original.height))
        val w = (original.width * scale).toInt().coerceAtLeast(1)
        val h = (original.height * scale).toInt().coerceAtLeast(1)
        val scaled = Bitmap.createScaledBitmap(original, w, h, true)
        var quality = 85
        var bytes: ByteArray
        do {
            val out = ByteArrayOutputStream()
            scaled.compress(Bitmap.CompressFormat.JPEG, quality, out)
            bytes = out.toByteArray()
            quality -= 10
        } while (bytes.size > 280_000 && quality > 40)
        val b64 = Base64.encodeToString(bytes, Base64.NO_WRAP)
        ("data:image/jpeg;base64,$b64") to scaled
    } catch (_: Exception) { null to null }
}
