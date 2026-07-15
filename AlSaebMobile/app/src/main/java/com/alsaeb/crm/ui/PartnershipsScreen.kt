package com.alsaeb.crm.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.alsaeb.crm.data.*
import com.alsaeb.crm.ui.theme.Gold
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.launch

private fun fmtPct(d: Double?): String = "${(d ?: 0.0).toInt()}%"

@Composable
fun PartnershipsScreen() {
    val scope = rememberCoroutineScope()
    val snackbar = remember { SnackbarHostState() }
    var my by remember { mutableStateOf<PartnershipMyData?>(null) }
    var loading by remember { mutableStateOf(true) }
    var busy by remember { mutableStateOf(false) }

    suspend fun reload() {
        loading = true
        Repo.ptMy().onSuccess { my = it }.onFailure { my = PartnershipMyData(null, null, emptyList(), 0, null) }
        loading = false
    }
    LaunchedEffect(Unit) { reload() }

    fun act(block: suspend () -> Result<Unit>, ok: String) {
        busy = true
        scope.launch {
            block().onSuccess { snackbar.showSnackbar(ok); reload() }
                .onFailure { snackbar.showSnackbar(it.message ?: "خطأ") }
            busy = false
        }
    }

    Scaffold(snackbarHost = { SnackbarHost(snackbar) }) { pad ->
        Column(Modifier.fillMaxSize().padding(pad)) {
            Text("الشراكات", fontSize = 20.sp, fontWeight = FontWeight.ExtraBold, color = Gold,
                modifier = Modifier.padding(start = 20.dp, end = 20.dp, top = 18.dp, bottom = 2.dp))
            Text("اشتغل مع زميل: ليدز مشتركة + تقسيم عمولة", fontSize = 12.5.sp,
                color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.55f),
                modifier = Modifier.padding(start = 20.dp, end = 20.dp, bottom = 8.dp))

            if (loading) { Box(Modifier.fillMaxSize(), Alignment.Center) { CircularProgressIndicator() }; return@Column }
            val m = my ?: return@Column

            LazyColumn(Modifier.fillMaxSize().padding(horizontal = 16.dp), contentPadding = PaddingValues(vertical = 8.dp)) {
                val incoming = m.incoming ?: emptyList()
                if (incoming.isNotEmpty()) {
                    item { Title("📨 دعوات واردة") }
                    items(incoming) { inv ->
                        Card(Modifier.fillMaxWidth().padding(bottom = 10.dp), shape = RoundedCornerShape(14.dp)) {
                            Column(Modifier.padding(14.dp)) {
                                Text(inv.requester?.full_name ?: inv.requester?.email ?: "زميل", fontWeight = FontWeight.Bold)
                                Text("نسبتك: ${fmtPct(inv.partner_share)} · نسبته: ${fmtPct(inv.requester_share)}" +
                                    (if (inv.share_all == true) " · كل الليدز" else ""),
                                    fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.6f))
                                Spacer(Modifier.height(8.dp))
                                Row {
                                    Button(onClick = { act({ Repo.ptAccept(inv.id ?: "") }, "الشراكة بقت نشطة 🎉") }, enabled = !busy) { Text("قبول") }
                                    Spacer(Modifier.width(8.dp))
                                    OutlinedButton(onClick = { act({ Repo.ptReject(inv.id ?: "") }, "تم الرفض") }, enabled = !busy) { Text("رفض") }
                                }
                            }
                        }
                    }
                }

                val p = m.partnership
                when {
                    p != null && p.status == "active" -> {
                        item {
                            val iAmReq = m.i_am == "requester"
                            val myShare = if (iAmReq) p.requester_share else p.partner_share
                            val hisShare = if (iAmReq) p.partner_share else p.requester_share
                            Card(Modifier.fillMaxWidth().padding(bottom = 12.dp), shape = RoundedCornerShape(14.dp)) {
                                Column(Modifier.padding(16.dp)) {
                                    Text("شريكك الحالي", fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.6f))
                                    Text(m.partner?.full_name ?: m.partner?.email ?: "—", fontWeight = FontWeight.Bold, fontSize = 17.sp)
                                    Spacer(Modifier.height(6.dp))
                                    Text("تقسيم العمولة: إنت ${fmtPct(myShare)} · هو ${fmtPct(hisShare)}", fontSize = 13.sp)
                                    Text(if (p.share_all == true) "✅ مشاركة كل الليدز" else "مشاركة يدوية", fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.55f))
                                    Spacer(Modifier.height(10.dp))
                                    OutlinedButton(onClick = { act({ Repo.ptEnd(p.id ?: "") }, "تم فسخ الشراكة") }, enabled = !busy) {
                                        Text("فسخ الشراكة", color = Color(0xFFDC2626))
                                    }
                                }
                            }
                        }
                        item { SharedLeads(shareAll = p.share_all == true, busy = busy, snackbar = snackbar, scope = scope) }
                    }
                    p != null && p.status == "pending" -> {
                        item {
                            Card(Modifier.fillMaxWidth().padding(bottom = 12.dp), shape = RoundedCornerShape(14.dp)) {
                                Column(Modifier.padding(16.dp)) {
                                    Text("⏳ دعوة معلّقة", fontWeight = FontWeight.Bold)
                                    Text("في انتظار رد ${m.partner?.full_name ?: "الزميل"}", fontSize = 13.sp, color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.6f))
                                    Spacer(Modifier.height(8.dp))
                                    OutlinedButton(onClick = { act({ Repo.ptEnd(p.id ?: "") }, "تم الإلغاء") }, enabled = !busy) { Text("إلغاء الدعوة") }
                                }
                            }
                        }
                    }
                    else -> {
                        item { Invite(busy = busy, onInvited = { scope.launch { reload() } }, snackbar = snackbar, scope = scope) }
                    }
                }
                item { Spacer(Modifier.height(20.dp)) }
            }
        }
    }
}

@Composable
private fun Invite(busy: Boolean, onInvited: () -> Unit, snackbar: SnackbarHostState, scope: CoroutineScope) {
    var colleagues by remember { mutableStateOf<List<Colleague>>(emptyList()) }
    var expanded by remember { mutableStateOf(false) }
    var selected by remember { mutableStateOf<Colleague?>(null) }
    var myShare by remember { mutableStateOf("50") }
    var shareAll by remember { mutableStateOf(false) }
    var sending by remember { mutableStateOf(false) }
    var leads by remember { mutableStateOf<List<Lead>>(emptyList()) }
    var picked by remember { mutableStateOf(setOf<String>()) }
    LaunchedEffect(Unit) {
        Repo.ptColleagues().onSuccess { colleagues = it }
        Repo.leads().onSuccess { leads = it }
    }

    val myPct = myShare.toIntOrNull() ?: 50
    Card(Modifier.fillMaxWidth(), shape = RoundedCornerShape(14.dp)) {
        Column(Modifier.padding(16.dp)) {
            Text("🤝 ادعُ شريك", fontWeight = FontWeight.Bold, fontSize = 15.sp)
            Spacer(Modifier.height(10.dp))
            Box {
                OutlinedButton(onClick = { expanded = true }, modifier = Modifier.fillMaxWidth()) {
                    Text(selected?.let { it.full_name ?: it.email ?: "—" } ?: "اختر زميل")
                }
                DropdownMenu(expanded = expanded, onDismissRequest = { expanded = false }) {
                    if (colleagues.isEmpty()) DropdownMenuItem(text = { Text("مفيش زملاء متاحين") }, onClick = { expanded = false })
                    colleagues.forEach { c ->
                        DropdownMenuItem(text = { Text(c.full_name ?: c.email ?: "—") }, onClick = { selected = c; expanded = false })
                    }
                }
            }
            Spacer(Modifier.height(10.dp))
            OutlinedTextField(
                value = myShare,
                onValueChange = { if (it.length <= 3 && it.all(Char::isDigit)) myShare = it },
                label = { Text("نسبتك % — نسبة الشريك ${100 - myPct}%") },
                singleLine = true, modifier = Modifier.fillMaxWidth()
            )
            Spacer(Modifier.height(8.dp))
            Row(verticalAlignment = Alignment.CenterVertically) {
                Checkbox(checked = shareAll, onCheckedChange = { shareAll = it })
                Text("شارك كل الليدز أوتوماتيك", fontSize = 13.sp)
            }
            Spacer(Modifier.height(8.dp))
            if (!shareAll) {
                Text("الليدز اللي هتشاركها معاه (اختياري — علّم ✓):", fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.6f))
                Spacer(Modifier.height(6.dp))
                Column(Modifier.fillMaxWidth().heightIn(max = 220.dp).verticalScroll(rememberScrollState())) {
                    if (leads.isEmpty()) Text("مفيش ليدز عندك", fontSize = 13.sp, color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.5f), modifier = Modifier.padding(vertical = 8.dp))
                    leads.forEach { l ->
                        val id = l.id ?: return@forEach
                        Row(Modifier.fillMaxWidth().clickable { picked = if (picked.contains(id)) picked - id else picked + id },
                            verticalAlignment = Alignment.CenterVertically) {
                            Checkbox(checked = picked.contains(id), onCheckedChange = { picked = if (it) picked + id else picked - id })
                            Text((l.name ?: "بدون اسم") + "  " + (l.phone ?: ""), fontSize = 13.sp)
                        }
                    }
                }
                Spacer(Modifier.height(8.dp))
            }
            Button(
                onClick = {
                    val c = selected
                    val ms = myShare.toIntOrNull()
                    if (c?.id == null) { scope.launch { snackbar.showSnackbar("اختر زميل") }; return@Button }
                    if (ms == null || ms !in 0..100) { scope.launch { snackbar.showSnackbar("نسبة غلط") }; return@Button }
                    sending = true
                    scope.launch {
                        Repo.ptInvite(c.id, ms.toDouble(), (100 - ms).toDouble(), shareAll)
                            .onSuccess {
                                if (!shareAll) picked.forEach { lid -> Repo.ptShareLead(lid) }
                                val extra = if (!shareAll && picked.isNotEmpty()) " + شاركت ${picked.size} ليد" else ""
                                snackbar.showSnackbar("تم إرسال الدعوة 🤝" + extra); onInvited()
                            }
                            .onFailure { snackbar.showSnackbar(it.message ?: "خطأ") }
                        sending = false
                    }
                },
                enabled = !busy && !sending, modifier = Modifier.fillMaxWidth()
            ) { Text("إرسال الدعوة") }
        }
    }
}

@Composable
private fun SharedLeads(shareAll: Boolean, busy: Boolean, snackbar: SnackbarHostState, scope: CoroutineScope) {
    var leads by remember { mutableStateOf<List<Lead>>(emptyList()) }
    var myLeads by remember { mutableStateOf<List<Lead>>(emptyList()) }
    var pickerOpen by remember { mutableStateOf(false) }
    var expanded by remember { mutableStateOf(false) }
    var selected by remember { mutableStateOf<Lead?>(null) }

    suspend fun load() { Repo.ptSharedLeads().onSuccess { leads = it.leads ?: emptyList() } }
    LaunchedEffect(Unit) { load() }

    Card(Modifier.fillMaxWidth(), shape = RoundedCornerShape(14.dp)) {
        Column(Modifier.padding(16.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("الليدز المشتركة (${leads.size})", fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
                if (!shareAll) {
                    TextButton(onClick = {
                        pickerOpen = !pickerOpen
                        if (pickerOpen && myLeads.isEmpty()) scope.launch { Repo.leads().onSuccess { myLeads = it } }
                    }) { Text("+ شارك ليد") }
                }
            }
            if (pickerOpen && !shareAll) {
                Box {
                    OutlinedButton(onClick = { expanded = true }, modifier = Modifier.fillMaxWidth()) {
                        Text(selected?.let { "${it.name ?: "—"} · ${it.phone ?: ""}" } ?: "اختر ليد من ليدزك")
                    }
                    DropdownMenu(expanded = expanded, onDismissRequest = { expanded = false }) {
                        if (myLeads.isEmpty()) DropdownMenuItem(text = { Text("مفيش ليدز") }, onClick = { expanded = false })
                        myLeads.forEach { l ->
                            DropdownMenuItem(text = { Text("${l.name ?: "—"} · ${l.phone ?: ""}") }, onClick = { selected = l; expanded = false })
                        }
                    }
                }
                Spacer(Modifier.height(8.dp))
                Button(onClick = {
                    val l = selected
                    if (l?.id == null) { scope.launch { snackbar.showSnackbar("اختر ليد") }; return@Button }
                    scope.launch {
                        Repo.ptShareLead(l.id).onSuccess { snackbar.showSnackbar("تمت المشاركة ✅"); selected = null; pickerOpen = false; load() }
                            .onFailure { snackbar.showSnackbar(it.message ?: "خطأ") }
                    }
                }, enabled = !busy, modifier = Modifier.fillMaxWidth()) { Text("شارك") }
            }
            Spacer(Modifier.height(8.dp))
            if (leads.isEmpty()) {
                Text(if (shareAll) "كل ليدزكم متشاركة تلقائياً" else "مفيش ليدز مشتركة لسه", fontSize = 13.sp, color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.5f))
            } else {
                leads.forEach { l ->
                    Row(Modifier.fillMaxWidth().padding(vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) {
                            Text(l.name ?: "بدون اسم", fontWeight = FontWeight.SemiBold, fontSize = 14.sp)
                            Text(l.phone ?: "", fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.55f))
                        }
                        if (!shareAll) TextButton(onClick = {
                            scope.launch { Repo.ptUnshareLead(l.id ?: "").onSuccess { snackbar.showSnackbar("تم الإلغاء"); load() }.onFailure { snackbar.showSnackbar(it.message ?: "خطأ") } }
                        }) { Text("إلغاء", color = Color(0xFFDC2626)) }
                    }
                }
            }
        }
    }
}

@Composable
private fun Title(t: String) {
    Text(t, fontWeight = FontWeight.Bold, fontSize = 15.sp, modifier = Modifier.padding(vertical = 8.dp))
}
