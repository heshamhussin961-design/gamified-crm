package com.alsaeb.crm

import android.Manifest
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.Surface
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.unit.LayoutDirection
import com.alsaeb.crm.data.Repo
import com.alsaeb.crm.data.Session
import com.alsaeb.crm.notif.Notifs
import com.alsaeb.crm.ui.AppUpdateChecker
import com.alsaeb.crm.ui.LoginScreen
import com.alsaeb.crm.ui.RootScreen
import com.alsaeb.crm.ui.theme.AlSaebTheme
import com.google.firebase.messaging.FirebaseMessaging
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        Session.init(this)
        Notifs.ensureChannel(this)
        enableEdgeToEdge()
        setContent {
            AlSaebTheme {
                CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Rtl) {
                    Surface(Modifier.fillMaxSize()) {
                        val ctx = LocalContext.current
                        var loggedIn by remember { mutableStateOf(Session.isLoggedIn) }

                        val notifPerm = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { }
                        LaunchedEffect(loggedIn) {
                            if (loggedIn) {
                                if (Build.VERSION.SDK_INT >= 33) notifPerm.launch(Manifest.permission.POST_NOTIFICATIONS)
                                // سجّل توكن FCM للجهاز عند السيرفر (للإشعارات والتطبيق مقفول)
                                try {
                                    FirebaseMessaging.getInstance().token.addOnSuccessListener { tok ->
                                        CoroutineScope(Dispatchers.IO).launch { Repo.registerPushToken(tok) }
                                    }
                                } catch (_: Exception) {}
                                Notifs.pollLoop(ctx)
                            }
                        }

                        if (loggedIn) RootScreen()
                        else LoginScreen(onLoggedIn = { loggedIn = true })

                        // فحص التحديثات (OTA) — يظهر دايالوج لو فيه نسخة أحدث
                        AppUpdateChecker()
                    }
                }
            }
        }
    }
}
