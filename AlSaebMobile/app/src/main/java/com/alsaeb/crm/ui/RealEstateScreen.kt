package com.alsaeb.crm.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import com.alsaeb.crm.data.*
import com.alsaeb.crm.ui.theme.Gold
import kotlinx.coroutines.launch

@Composable
fun RealEstateScreen() {
    var tab by remember { mutableStateOf(0) }
    var query by remember { mutableStateOf("") }
    var refreshKey by remember { mutableStateOf(0) }
    var leadSel by remember { mutableStateOf<Lead?>(null) }
    var listingSel by remember { mutableStateOf<Listing?>(null) }
    var projectSel by remember { mutableStateOf<Project?>(null) }
    var showAddLead by remember { mutableStateOf(false) }

    leadSel?.let { sel -> BackHandler { leadSel = null }; LeadDetailScreen(sel) { leadSel = null }; return }
    listingSel?.let { sel -> BackHandler { listingSel = null }; ListingDetailScreen(sel) { listingSel = null }; return }
    projectSel?.let { sel -> BackHandler { projectSel = null }; ProjectDetailScreen(sel) { projectSel = null }; return }

    val titles = listOf("الليدز", "العقارات", "المشاريع")
    Column(Modifier.fillMaxSize()) {
        Row(
            Modifier.fillMaxWidth().padding(start = 20.dp, end = 20.dp, top = 18.dp, bottom = 6.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text("الليدز والعقارات", fontSize = 20.sp, fontWeight = FontWeight.ExtraBold, color = Gold, modifier = Modifier.weight(1f))
            if (tab == 0) IconButton(onClick = { showAddLead = true }) { Icon(Icons.Filled.Add, "إضافة ليد", tint = Gold) }
            IconButton(onClick = { refreshKey++ }) { Icon(Icons.Filled.Refresh, "تحديث") }
        }
        OutlinedTextField(
            value = query, onValueChange = { query = it },
            placeholder = { Text("بحث...") },
            leadingIcon = { Icon(Icons.Filled.Search, null) },
            singleLine = true,
            modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 4.dp)
        )
        TabRow(selectedTabIndex = tab) {
            titles.forEachIndexed { i, t -> Tab(selected = tab == i, onClick = { tab = i }, text = { Text(t) }) }
        }
        when (tab) {
            0 -> LeadsTab(query, refreshKey) { leadSel = it }
            1 -> ListingsTab(query, refreshKey) { listingSel = it }
            else -> ProjectsTab(query, refreshKey) { projectSel = it }
        }
    }

    if (showAddLead) AddLeadDialog(onDismiss = { showAddLead = false }, onAdded = { showAddLead = false; refreshKey++ })
}

@Composable
private fun AddLeadDialog(onDismiss: () -> Unit, onAdded: () -> Unit) {
    val scope = rememberCoroutineScope()
    var name by remember { mutableStateOf("") }
    var phone by remember { mutableStateOf("") }
    var email by remember { mutableStateOf("") }
    var notes by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var err by remember { mutableStateOf<String?>(null) }

    AlertDialog(
        onDismissRequest = { if (!busy) onDismiss() },
        title = { Text("➕ ليد جديد", fontWeight = FontWeight.Bold, color = Gold) },
        text = {
            Column {
                OutlinedTextField(name, { name = it }, label = { Text("الاسم") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                Spacer(Modifier.height(8.dp))
                OutlinedTextField(phone, { phone = it }, label = { Text("رقم الموبايل") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                Spacer(Modifier.height(8.dp))
                OutlinedTextField(email, { email = it }, label = { Text("الإيميل (اختياري)") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                Spacer(Modifier.height(8.dp))
                OutlinedTextField(notes, { notes = it }, label = { Text("ملاحظة (اختياري)") }, modifier = Modifier.fillMaxWidth())
                err?.let { Spacer(Modifier.height(6.dp)); Text(it, color = MaterialTheme.colorScheme.error, fontSize = 12.sp) }
            }
        },
        confirmButton = {
            TextButton(enabled = !busy, onClick = {
                if (name.isBlank() && phone.isBlank()) { err = "اكتب الاسم أو الموبايل على الأقل"; return@TextButton }
                busy = true; err = null
                scope.launch {
                    Repo.createLead(name, phone, email, notes)
                        .onSuccess { busy = false; onAdded() }
                        .onFailure { busy = false; err = it.message ?: "فشل الإضافة" }
                }
            }) { Text(if (busy) "جاري الحفظ…" else "حفظ") }
        },
        dismissButton = { TextButton(enabled = !busy, onClick = onDismiss) { Text("إلغاء") } }
    )
}

@Composable
private fun <T> ListLoader(
    reloadKey: Int,
    load: suspend () -> Result<List<T>>,
    empty: String,
    query: String,
    filter: (T, String) -> Boolean,
    row: @Composable (T) -> Unit
) {
    var all by remember { mutableStateOf<List<T>?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(reloadKey) { all = null; error = null; load().onSuccess { all = it }.onFailure { error = it.message } }
    val list = all?.let { if (query.isBlank()) it else it.filter { x -> filter(x, query.trim().lowercase()) } }
    when {
        error != null -> Box(Modifier.fillMaxSize(), Alignment.Center) { Text(error!!, color = MaterialTheme.colorScheme.error) }
        all == null -> Box(Modifier.fillMaxSize(), Alignment.Center) { CircularProgressIndicator() }
        list!!.isEmpty() -> Box(Modifier.fillMaxSize(), Alignment.Center) { Text(if (query.isBlank()) empty else "لا توجد نتائج للبحث", color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.5f)) }
        else -> Column(Modifier.fillMaxSize()) {
            Text(
                "العدد: ${list!!.size}",
                fontSize = 12.sp, fontWeight = FontWeight.Bold, color = Gold,
                modifier = Modifier.padding(start = 20.dp, end = 20.dp, top = 8.dp, bottom = 2.dp)
            )
            LazyColumn(Modifier.fillMaxSize().padding(horizontal = 16.dp), contentPadding = PaddingValues(vertical = 8.dp)) {
                items(list) { row(it) }
            }
        }
    }
}

private fun has(vararg fields: String?, q: String) = fields.any { it != null && it.lowercase().contains(q) }

@Composable
private fun LeadsTab(query: String, key: Int, onOpen: (Lead) -> Unit) =
    ListLoader(key, { Repo.leads() }, "لا توجد ليدز متعيّنة ليك", query, { l, q -> has(l.name, l.phone, q = q) }) { l: Lead ->
        Card(Modifier.fillMaxWidth().padding(bottom = 10.dp).clickable { onOpen(l) }, shape = RoundedCornerShape(14.dp)) {
            Column(Modifier.padding(14.dp)) {
                Text(l.name ?: l.phone ?: "—", fontWeight = FontWeight.Bold, fontSize = 15.sp)
                Spacer(Modifier.height(3.dp))
                Text(l.phone ?: "", color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.6f), fontSize = 13.sp)
                Spacer(Modifier.height(6.dp))
                AssistChip(onClick = { onOpen(l) }, label = { Text(statusAr(l.status)) })
                l.created_at?.let {
                    Spacer(Modifier.height(6.dp))
                    Text("📅 تاريخ الإضافة: ${fmtDate(it)}", color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.55f), fontSize = 12.sp)
                }
            }
        }
    }

@Composable
private fun ListingsTab(query: String, key: Int, onOpen: (Listing) -> Unit) =
    ListLoader(key, { Repo.listings() }, "لا توجد عقارات", query, { l, q -> has(l.title, l.location, l.city, l.district, q = q) }) { l: Listing ->
        Card(Modifier.fillMaxWidth().padding(bottom = 10.dp).clickable { onOpen(l) }, shape = RoundedCornerShape(14.dp)) {
            Column {
                l.images?.firstOrNull()?.let { img ->
                    AsyncImage(img, null, Modifier.fillMaxWidth().height(150.dp).clip(RoundedCornerShape(topStart = 14.dp, topEnd = 14.dp)), contentScale = ContentScale.Crop)
                }
                Column(Modifier.padding(14.dp)) {
                    Text(money(l.price, l.currency), fontWeight = FontWeight.ExtraBold, color = Gold, fontSize = 16.sp)
                    Spacer(Modifier.height(3.dp))
                    Text(l.title ?: "—", fontWeight = FontWeight.Bold, fontSize = 14.sp, maxLines = 2)
                    Spacer(Modifier.height(4.dp))
                    Text("📍 ${l.location ?: l.city ?: "—"}" + (l.bedrooms?.let { " · 🛏️ $it" } ?: ""),
                        color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.6f), fontSize = 12.sp)
                }
            }
        }
    }

@Composable
private fun ProjectsTab(query: String, key: Int, onOpen: (Project) -> Unit) =
    ListLoader(key, { Repo.offplan() }, "لا توجد مشاريع", query, { p, q -> has(p.name, p.developer, p.location, q = q) }) { p: Project ->
        Card(Modifier.fillMaxWidth().padding(bottom = 10.dp).clickable { onOpen(p) }, shape = RoundedCornerShape(14.dp)) {
            Column {
                p.images?.firstOrNull()?.let { img ->
                    AsyncImage(img, null, Modifier.fillMaxWidth().height(150.dp).clip(RoundedCornerShape(topStart = 14.dp, topEnd = 14.dp)), contentScale = ContentScale.Crop)
                }
                Column(Modifier.padding(14.dp)) {
                    Text(p.name ?: "—", fontWeight = FontWeight.ExtraBold, fontSize = 15.sp)
                    Spacer(Modifier.height(3.dp))
                    Text("🏢 ${p.developer ?: "—"} · 📍 ${p.location ?: "—"}", color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.6f), fontSize = 12.sp)
                    p.price_from?.let { Spacer(Modifier.height(5.dp)); Text("تبدأ من ${fmt(it)} AED", color = Gold, fontWeight = FontWeight.Bold, fontSize = 13.sp) }
                }
            }
        }
    }

fun fmtDate(iso: String?): String {
    if (iso.isNullOrBlank()) return "—"
    return try {
        val zone = java.time.ZoneId.systemDefault()
        val zdt: java.time.ZonedDateTime = try {
            // نص فيه أوفست/Z (مثل ...+00:00 أو ...Z)
            java.time.OffsetDateTime.parse(iso).atZoneSameInstant(zone)
        } catch (e: Exception) {
            // نص بدون منطقة زمنية — نعتبره UTC ونحوّله للتوقيت المحلي
            java.time.LocalDateTime.parse(iso.substring(0, 19))
                .atZone(java.time.ZoneOffset.UTC).withZoneSameInstant(zone)
        }
        java.time.format.DateTimeFormatter.ofPattern("dd-MM-yyyy  HH:mm:ss").format(zdt)
    } catch (e: Exception) {
        iso.take(19).replace("T", "  ")
    }
}
fun fmt(n: Double): String = "%,d".format(n.toLong())
fun money(p: Double?, c: String?): String = if (p == null) "السعر عند الطلب" else "${fmt(p)} ${c ?: "AED"}"
private fun statusAr(s: String?): String = when (s) {
    "new" -> "جديد"; "contacted" -> "تم التواصل"; "interested" -> "مهتم"; "negotiation" -> "تفاوض"
    "closed_won" -> "فاز"; "closed_lost" -> "خسارة"; "no_answer" -> "لم يرد"; "meeting_set" -> "موعد"
    else -> s ?: "—"
}
