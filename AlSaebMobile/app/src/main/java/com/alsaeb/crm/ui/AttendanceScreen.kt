package com.alsaeb.crm.ui

import android.Manifest
import android.content.pm.PackageManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import com.alsaeb.crm.data.Repo
import com.alsaeb.crm.location.LocationHelper
import com.alsaeb.crm.ui.theme.Gold
import kotlinx.coroutines.launch

@Composable
fun AttendanceScreen() {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val snackbar = remember { SnackbarHostState() }

    var status by remember { mutableStateOf<String?>(null) }   // not_checked_in | checked_in | checked_out
    var checkInTime by remember { mutableStateOf<String?>(null) }
    var attKind by remember { mutableStateOf<String?>(null) }   // present | late
    var busy by remember { mutableStateOf(false) }
    var loading by remember { mutableStateOf(true) }

    suspend fun refresh() {
        Repo.attStatus().onSuccess { status = it.status; checkInTime = it.record?.check_in; attKind = it.record?.status }
        loading = false
    }
    LaunchedEffect(Unit) { refresh() }

    fun doCheckin() {
        busy = true
        scope.launch {
            val fix = LocationHelper.current(ctx)
            if (fix == null) {
                busy = false; snackbar.showSnackbar("تعذّر تحديد موقعك — فعّل الـ GPS وحاول تاني"); return@launch
            }
            Repo.checkin(fix.lat, fix.lng, fix.accuracy)
                .onSuccess { snackbar.showSnackbar("تم تسجيل حضورك ✅"); refresh() }
                .onFailure { snackbar.showSnackbar(it.message ?: "فشل تسجيل الحضور") }
            busy = false
        }
    }

    val permLauncher = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        if (granted) doCheckin()
        else scope.launch { snackbar.showSnackbar("لازم تسمح بالوصول للموقع عشان تسجّل حضور") }
    }

    fun onCheckinClicked() {
        val ok = ContextCompat.checkSelfPermission(ctx, Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED
        if (ok) doCheckin() else permLauncher.launch(Manifest.permission.ACCESS_FINE_LOCATION)
    }

    fun onCheckout() {
        busy = true
        scope.launch {
            Repo.checkout().onSuccess { snackbar.showSnackbar("تم تسجيل انصرافك ✅"); refresh() }
                .onFailure { snackbar.showSnackbar(it.message ?: "فشل تسجيل الانصراف") }
            busy = false
        }
    }

    Scaffold(snackbarHost = { SnackbarHost(snackbar) }) { pad ->
        Column(
            Modifier.fillMaxSize().padding(pad).padding(24.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.Center
        ) {
            Text("الحضور والانصراف", fontSize = 22.sp, fontWeight = FontWeight.ExtraBold, color = Gold)
            Spacer(Modifier.height(36.dp))

            if (loading) { CircularProgressIndicator(); return@Column }

            val isIn = status == "checked_in"
            val isOut = status == "checked_out"
            val dotColor = if (isIn) Color(0xFF16A34A) else if (isOut) Color(0xFF94A3B8) else Color(0xFFE08A3C)
            val label = when (status) { "checked_in" -> "حاضر الآن"; "checked_out" -> "سجّلت انصراف"; else -> "لم تسجّل حضور بعد" }

            Surface(shape = CircleShape, color = dotColor.copy(alpha = 0.15f), modifier = Modifier.size(120.dp)) {
                Box(Modifier.fillMaxSize(), Alignment.Center) {
                    Surface(shape = CircleShape, color = dotColor, modifier = Modifier.size(20.dp)) {}
                }
            }
            Spacer(Modifier.height(18.dp))
            Text(label, fontSize = 18.sp, fontWeight = FontWeight.Bold)
            checkInTime?.let { Spacer(Modifier.height(4.dp)); Text("وقت الحضور: ${timeOf(it)}", color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.6f), fontSize = 13.sp) }
            if (attKind == "late") {
                Spacer(Modifier.height(8.dp))
                Surface(shape = RoundedCornerShape(999.dp), color = Color(0xFFDC2626).copy(alpha = 0.15f)) {
                    Text("⏰ متأخر", color = Color(0xFFDC2626), fontWeight = FontWeight.Bold, fontSize = 12.sp,
                        modifier = Modifier.padding(horizontal = 12.dp, vertical = 4.dp))
                }
            }

            Spacer(Modifier.height(40.dp))
            when {
                isOut -> Text("شكراً، تم تسجيل يومك ✅", color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.6f))
                isIn -> Button(onClick = { onCheckout() }, enabled = !busy,
                    colors = ButtonDefaults.buttonColors(containerColor = Color(0xFFDC2626)),
                    modifier = Modifier.fillMaxWidth().height(54.dp)) {
                    if (busy) CircularProgressIndicator(Modifier.size(22.dp), color = Color.White, strokeWidth = 2.dp)
                    else Text("تسجيل انصراف", fontSize = 16.sp, fontWeight = FontWeight.Bold)
                }
                else -> Button(onClick = { onCheckinClicked() }, enabled = !busy,
                    modifier = Modifier.fillMaxWidth().height(54.dp)) {
                    if (busy) CircularProgressIndicator(Modifier.size(22.dp), color = MaterialTheme.colorScheme.onPrimary, strokeWidth = 2.dp)
                    else Text("📍 تسجيل حضور (بالموقع)", fontSize = 16.sp, fontWeight = FontWeight.Bold)
                }
            }
            Spacer(Modifier.height(14.dp))
            Text("بنستخدم موقعك للتأكد إنك بالمكتب وقت تسجيل الحضور.",
                fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.5f),
                modifier = Modifier.fillMaxWidth(), textAlign = androidx.compose.ui.text.style.TextAlign.Center)
        }
    }
}

private fun timeOf(iso: String): String = try {
    val t = iso.substringAfter('T').take(5)
    t
} catch (_: Exception) { iso }
