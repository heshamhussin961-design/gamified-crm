package com.alsaeb.crm.ui

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import com.alsaeb.crm.data.Listing
import com.alsaeb.crm.data.Project
import com.alsaeb.crm.ui.theme.Gold

@Composable
private fun Images(imgs: List<String>?) {
    if (imgs.isNullOrEmpty()) return
    LazyRow(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        items(imgs) { url ->
            AsyncImage(url, null, Modifier.height(200.dp).fillParentMaxWidth(0.92f).clip(RoundedCornerShape(14.dp)), contentScale = ContentScale.Crop)
        }
    }
}

@Composable
private fun Row2(k: String, v: String?) {
    if (v.isNullOrBlank()) return
    Row(Modifier.fillMaxWidth().padding(vertical = 6.dp), horizontalArrangement = Arrangement.SpaceBetween) {
        Text(k, color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.6f), fontSize = 13.sp)
        Text(v, fontWeight = FontWeight.SemiBold, fontSize = 14.sp)
    }
    HorizontalDivider()
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ListingDetailScreen(l: Listing, onBack: () -> Unit) {
    Scaffold(topBar = {
        TopAppBar(title = { Text("تفاصيل العقار") },
            navigationIcon = { IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "رجوع") } })
    }) { pad ->
        Column(Modifier.fillMaxSize().padding(pad).padding(16.dp).verticalScroll(rememberScrollState())) {
            Images(l.images)
            Spacer(Modifier.height(14.dp))
            Text(money(l.price, l.currency), color = Gold, fontWeight = FontWeight.ExtraBold, fontSize = 22.sp)
            Spacer(Modifier.height(6.dp))
            Text(l.title ?: "—", fontWeight = FontWeight.Bold, fontSize = 16.sp)
            Spacer(Modifier.height(14.dp))
            Row2("النوع", if (l.listing_type == "sale") "بيع" else "إيجار")
            Row2("نوع العقار", l.property_type)
            Row2("الحالة", l.status)
            Row2("غرف النوم", l.bedrooms?.toString())
            Row2("الحمامات", l.bathrooms?.toString())
            Row2("المساحة", l.area_sqft?.let { "${it.toLong()} sqft" })
            Row2("المنطقة", l.district ?: l.location)
            Row2("المدينة", l.city)
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ProjectDetailScreen(p: Project, onBack: () -> Unit) {
    Scaffold(topBar = {
        TopAppBar(title = { Text("تفاصيل المشروع") },
            navigationIcon = { IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "رجوع") } })
    }) { pad ->
        Column(Modifier.fillMaxSize().padding(pad).padding(16.dp).verticalScroll(rememberScrollState())) {
            Images(p.images)
            Spacer(Modifier.height(14.dp))
            Text(p.name ?: "—", fontWeight = FontWeight.ExtraBold, fontSize = 20.sp)
            Spacer(Modifier.height(10.dp))
            p.price_from?.let { Text("تبدأ من ${it.toLong()} AED", color = Gold, fontWeight = FontWeight.Bold, fontSize = 16.sp); Spacer(Modifier.height(10.dp)) }
            Row2("المطوّر", p.developer)
            Row2("الموقع", p.location)
            Row2("عدد الوحدات", p.total_units?.toString())
            Row2("الحالة", p.status)
        }
    }
}
