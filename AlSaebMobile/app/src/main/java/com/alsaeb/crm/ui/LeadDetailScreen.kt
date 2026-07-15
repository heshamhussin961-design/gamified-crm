package com.alsaeb.crm.ui

import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Call
import androidx.compose.material.icons.filled.Chat
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.alsaeb.crm.data.Lead
import com.alsaeb.crm.data.Note
import com.alsaeb.crm.data.Repo
import com.alsaeb.crm.ui.theme.Gold
import kotlinx.coroutines.launch

private val STATUSES = listOf(
    "new" to "جديد", "contacted" to "تم التواصل", "interested" to "مهتم",
    "meeting_set" to "موعد محدد", "negotiation" to "تفاوض",
    "closed_won" to "فاز", "closed_lost" to "خسارة", "no_answer" to "لم يرد"
)

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun LeadDetailScreen(lead: Lead, onBack: () -> Unit) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val snackbar = remember { SnackbarHostState() }
    var status by remember { mutableStateOf(lead.status ?: "new") }
    var notes by remember { mutableStateOf<List<Note>?>(null) }
    var newNote by remember { mutableStateOf("") }
    var statusMenu by remember { mutableStateOf(false) }

    fun reloadNotes() { scope.launch { Repo.notes(lead.id ?: "").onSuccess { notes = it } } }
    LaunchedEffect(Unit) { reloadNotes() }

    val phone = lead.phone ?: ""
    fun call() {
        if (phone.isBlank()) return
        ctx.startActivity(Intent(Intent.ACTION_DIAL, Uri.parse("tel:$phone")))
        scope.launch { lead.id?.let { Repo.logCall(it, "answered") } }
    }
    fun whatsapp() {
        val digits = phone.filter { it.isDigit() }
        if (digits.isBlank()) return
        try {
            ctx.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("https://wa.me/$digits")))
            scope.launch { lead.id?.let { Repo.logWhatsapp(it) } }
        } catch (_: Exception) { scope.launch { snackbar.showSnackbar("واتساب غير مثبّت") } }
    }

    Scaffold(
        snackbarHost = { SnackbarHost(snackbar) },
        topBar = {
            TopAppBar(
                title = { Text(lead.name ?: "تفاصيل الليد") },
                navigationIcon = { IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "رجوع") } }
            )
        }
    ) { pad ->
        Column(Modifier.fillMaxSize().padding(pad).padding(16.dp)) {
            Card(Modifier.fillMaxWidth(), shape = RoundedCornerShape(14.dp)) {
                Column(Modifier.padding(16.dp)) {
                    Text(lead.name ?: "—", fontWeight = FontWeight.ExtraBold, fontSize = 18.sp)
                    Spacer(Modifier.height(4.dp))
                    Text("📞 ${lead.phone ?: "—"}", fontSize = 14.sp)
                    lead.source?.let { Spacer(Modifier.height(2.dp)); Text("المصدر: $it", fontSize = 13.sp, color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.6f)) }
                    lead.created_at?.let { Spacer(Modifier.height(2.dp)); Text("📅 تاريخ الإضافة: ${fmtDate(it)}", fontSize = 13.sp, color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.6f)) }
                }
            }

            Spacer(Modifier.height(12.dp))
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Button(onClick = { call() }, modifier = Modifier.weight(1f).height(48.dp)) {
                    Icon(Icons.Filled.Call, null, Modifier.size(18.dp)); Spacer(Modifier.width(6.dp)); Text("اتصال")
                }
                Button(onClick = { whatsapp() }, modifier = Modifier.weight(1f).height(48.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = Color(0xFF25D366))) {
                    Icon(Icons.Filled.Chat, null, Modifier.size(18.dp)); Spacer(Modifier.width(6.dp)); Text("واتساب")
                }
            }

            Spacer(Modifier.height(12.dp))
            Text("الحالة", fontWeight = FontWeight.Bold, fontSize = 13.sp)
            Box {
                OutlinedButton(onClick = { statusMenu = true }, modifier = Modifier.fillMaxWidth()) {
                    Text(STATUSES.find { it.first == status }?.second ?: status)
                }
                DropdownMenu(expanded = statusMenu, onDismissRequest = { statusMenu = false }) {
                    STATUSES.forEach { (k, v) ->
                        DropdownMenuItem(text = { Text(v) }, onClick = {
                            statusMenu = false; status = k
                            scope.launch { Repo.setStatus(lead.id ?: "", k).onSuccess { snackbar.showSnackbar("تم تحديث الحالة ✅") }.onFailure { snackbar.showSnackbar(it.message ?: "خطأ") } }
                        })
                    }
                }
            }

            Spacer(Modifier.height(16.dp))
            Text("الملاحظات", fontWeight = FontWeight.Bold, fontSize = 14.sp, color = Gold)
            Spacer(Modifier.height(6.dp))
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                OutlinedTextField(newNote, { newNote = it }, placeholder = { Text("اكتب ملاحظة...") }, modifier = Modifier.weight(1f), maxLines = 3)
                Spacer(Modifier.width(8.dp))
                Button(onClick = {
                    val t = newNote.trim(); if (t.isBlank()) return@Button
                    scope.launch {
                        Repo.addNote(lead.id ?: "", t).onSuccess { newNote = ""; reloadNotes() }
                            .onFailure { snackbar.showSnackbar(it.message ?: "فشل") }
                    }
                }) { Text("إضافة") }
            }

            Spacer(Modifier.height(10.dp))
            when {
                notes == null -> Box(Modifier.fillMaxWidth().padding(20.dp), Alignment.Center) { CircularProgressIndicator(Modifier.size(26.dp)) }
                notes!!.isEmpty() -> Text("لا توجد ملاحظات بعد", color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.5f))
                else -> LazyColumn(Modifier.fillMaxWidth()) {
                    items(notes!!) { n ->
                        Card(Modifier.fillMaxWidth().padding(bottom = 8.dp), shape = RoundedCornerShape(12.dp)) {
                            Column(Modifier.padding(12.dp)) {
                                Text(n.note_text ?: n.content ?: "", fontSize = 14.sp)
                                Spacer(Modifier.height(3.dp))
                                Text((n.employees?.full_name ?: "") + "  ·  " + (n.created_at?.let { fmtDate(it) } ?: ""),
                                    fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.5f))
                            }
                        }
                    }
                }
            }
        }
    }
}
