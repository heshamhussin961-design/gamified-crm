package com.alsaeb.crm.ui

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.alsaeb.crm.data.Quest
import com.alsaeb.crm.data.Repo
import com.alsaeb.crm.ui.theme.Gold
import kotlinx.coroutines.launch

private fun questTitle(q: Quest): String =
    q.title ?: q.description ?: q.task_description ?: q.type ?: q.task_type ?: "مهمة"

@Composable
fun TasksScreen() {
    val scope = rememberCoroutineScope()
    val snackbar = remember { SnackbarHostState() }
    var pending by remember { mutableStateOf<List<Quest>?>(null) }
    var done by remember { mutableStateOf<List<Quest>?>(null) }
    var busyId by remember { mutableStateOf<String?>(null) }
    var showAdd by remember { mutableStateOf(false) }

    suspend fun reload() {
        Repo.quests("pending").onSuccess { pending = it }.onFailure { pending = emptyList() }
        Repo.quests("completed").onSuccess { done = it }.onFailure { done = emptyList() }
    }
    LaunchedEffect(Unit) { reload() }

    Scaffold(snackbarHost = { SnackbarHost(snackbar) }) { pad ->
        Column(Modifier.fillMaxSize().padding(pad)) {
            Row(
                Modifier.fillMaxWidth().padding(start = 20.dp, end = 20.dp, top = 18.dp, bottom = 8.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text("مهامي اليوم", fontSize = 20.sp, fontWeight = FontWeight.ExtraBold, color = Gold, modifier = Modifier.weight(1f))
                IconButton(onClick = { showAdd = true }) { Icon(Icons.Filled.Add, "إضافة مهمة", tint = Gold) }
            }

            if (pending == null || done == null) {
                Box(Modifier.fillMaxSize(), Alignment.Center) { CircularProgressIndicator() }
                return@Column
            }

            LazyColumn(Modifier.fillMaxSize().padding(horizontal = 16.dp), contentPadding = PaddingValues(vertical = 8.dp)) {
                item {
                    SectionHeader("🎯 مطلوب منك", pending!!.size, Color(0xFF2563EB))
                    if (pending!!.isEmpty()) EmptyLine("مفيش مهام متبقّية — تمام! 👏")
                }
                items(pending!!) { q ->
                    TaskCard(q, actionable = true, loading = busyId == q.id) {
                        busyId = q.id
                        scope.launch {
                            Repo.completeQuest(q.id ?: "").onSuccess {
                                snackbar.showSnackbar("تمّت المهمة ✅"); reload()
                            }.onFailure { snackbar.showSnackbar(it.message ?: "خطأ") }
                            busyId = null
                        }
                    }
                }
                item {
                    Spacer(Modifier.height(14.dp))
                    SectionHeader("✅ اللي خلّصته", done!!.size, Color(0xFF16A34A))
                    if (done!!.isEmpty()) EmptyLine("لسه مخلّصتش مهام النهاردة")
                }
                items(done!!) { q -> TaskCard(q, actionable = false, loading = false) {} }
                item { Spacer(Modifier.height(20.dp)) }
            }
        }

        if (showAdd) AddTaskDialog(
            onDismiss = { showAdd = false },
            onAdded = { showAdd = false; scope.launch { reload() } }
        )
    }
}

@Composable
private fun AddTaskDialog(onDismiss: () -> Unit, onAdded: () -> Unit) {
    val scope = rememberCoroutineScope()
    var title by remember { mutableStateOf("") }
    var desc by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var err by remember { mutableStateOf<String?>(null) }
    AlertDialog(
        onDismissRequest = { if (!busy) onDismiss() },
        title = { Text("➕ مهمة جديدة", fontWeight = FontWeight.Bold, color = Gold) },
        text = {
            Column {
                OutlinedTextField(title, { title = it }, label = { Text("عنوان المهمة") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                Spacer(Modifier.height(8.dp))
                OutlinedTextField(desc, { desc = it }, label = { Text("تفاصيل (اختياري)") }, modifier = Modifier.fillMaxWidth())
                err?.let { Spacer(Modifier.height(6.dp)); Text(it, color = MaterialTheme.colorScheme.error, fontSize = 12.sp) }
            }
        },
        confirmButton = {
            TextButton(enabled = !busy, onClick = {
                if (title.isBlank()) { err = "اكتب عنوان المهمة"; return@TextButton }
                busy = true; err = null
                scope.launch {
                    Repo.createQuest(title, desc)
                        .onSuccess { busy = false; onAdded() }
                        .onFailure { busy = false; err = it.message ?: "فشل الإضافة" }
                }
            }) { Text(if (busy) "جاري الحفظ…" else "حفظ") }
        },
        dismissButton = { TextButton(enabled = !busy, onClick = onDismiss) { Text("إلغاء") } }
    )
}

@Composable
private fun SectionHeader(title: String, count: Int, color: Color) {
    Row(Modifier.fillMaxWidth().padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(title, fontWeight = FontWeight.Bold, fontSize = 15.sp, modifier = Modifier.weight(1f))
        Surface(shape = RoundedCornerShape(999.dp), color = color.copy(alpha = 0.15f)) {
            Text(count.toString(), color = color, fontWeight = FontWeight.Bold, fontSize = 12.sp,
                modifier = Modifier.padding(horizontal = 10.dp, vertical = 3.dp))
        }
    }
}

@Composable
private fun EmptyLine(t: String) {
    Text(t, color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.5f), fontSize = 13.sp,
        modifier = Modifier.padding(vertical = 8.dp))
}

@Composable
private fun TaskCard(q: Quest, actionable: Boolean, loading: Boolean, onDone: () -> Unit) {
    Card(Modifier.fillMaxWidth().padding(bottom = 10.dp), shape = RoundedCornerShape(14.dp)) {
        Row(Modifier.padding(14.dp), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(questTitle(q), fontWeight = FontWeight.Bold, fontSize = 14.sp)
                q.leads?.let { ld ->
                    if (!ld.name.isNullOrBlank() || !ld.phone.isNullOrBlank()) {
                        Spacer(Modifier.height(3.dp))
                        Text("👤 ${ld.name ?: "—"}" + (ld.phone?.let { " · $it" } ?: ""),
                            fontSize = 12.5.sp, color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.6f))
                    }
                }
                q.xp_reward?.let { if (it > 0) { Spacer(Modifier.height(3.dp)); Text("+$it XP", fontSize = 12.sp, color = Gold, fontWeight = FontWeight.Bold) } }
            }
            if (actionable) {
                if (loading) CircularProgressIndicator(Modifier.size(22.dp), strokeWidth = 2.dp)
                else FilledTonalButton(onClick = onDone, contentPadding = PaddingValues(horizontal = 12.dp)) {
                    Icon(Icons.Filled.CheckCircle, null, Modifier.size(18.dp)); Spacer(Modifier.width(4.dp)); Text("تمّ")
                }
            } else {
                Icon(Icons.Filled.CheckCircle, null, tint = Color(0xFF16A34A), modifier = Modifier.size(24.dp))
            }
        }
    }
}
