package com.alsaeb.crm.notif

import com.alsaeb.crm.data.Repo
import com.google.firebase.messaging.FirebaseMessagingService
import com.google.firebase.messaging.RemoteMessage
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch

/** استقبال إشعارات FCM (Push) حتى والتطبيق مقفول */
class AlSaebMessagingService : FirebaseMessagingService() {

    override fun onNewToken(token: String) {
        CoroutineScope(Dispatchers.IO).launch {
            try { Repo.registerPushToken(token) } catch (_: Exception) {}
        }
    }

    override fun onMessageReceived(msg: RemoteMessage) {
        val title = msg.notification?.title ?: msg.data["title"] ?: "إشعار جديد"
        val body = msg.notification?.body ?: msg.data["body"] ?: msg.data["message"] ?: ""
        Notifs.display(applicationContext, title, body)
    }
}
