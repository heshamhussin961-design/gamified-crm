package com.alsaeb.crm.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.AccessTime
import androidx.compose.material.icons.filled.Apartment
import androidx.compose.material.icons.filled.Checklist
import androidx.compose.material.icons.filled.Handshake
import androidx.compose.material.icons.filled.Person
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector

private data class Dest(val label: String, val icon: ImageVector)

@Composable
fun RootScreen() {
    var index by remember { mutableStateOf(0) }
    val dests = listOf(
        Dest("الحضور", Icons.Filled.AccessTime),
        Dest("مهامي", Icons.Filled.Checklist),
        Dest("العقارات", Icons.Filled.Apartment),
        Dest("الشراكات", Icons.Filled.Handshake),
        Dest("حسابي", Icons.Filled.Person),
    )
    // زرّ الرجوع: من أي تبويب غير الأول يرجّع للأول؛ من الأول يخرج (سلوك أندرويد الطبيعي)
    BackHandler(enabled = index != 0) { index = 0 }
    Scaffold(
        bottomBar = {
            NavigationBar {
                dests.forEachIndexed { i, d ->
                    NavigationBarItem(
                        selected = index == i,
                        onClick = { index = i },
                        icon = { Icon(d.icon, d.label) },
                        label = { Text(d.label) }
                    )
                }
            }
        }
    ) { pad ->
        Box(Modifier.fillMaxSize().padding(pad)) {
            when (index) {
                0 -> AttendanceScreen()
                1 -> TasksScreen()
                2 -> RealEstateScreen()
                3 -> PartnershipsScreen()
                else -> ProfileScreen()
            }
        }
    }
}
