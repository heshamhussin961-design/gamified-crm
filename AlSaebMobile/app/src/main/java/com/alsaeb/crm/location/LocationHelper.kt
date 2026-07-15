package com.alsaeb.crm.location

import android.annotation.SuppressLint
import android.content.Context
import com.google.android.gms.location.LocationServices
import com.google.android.gms.location.Priority
import com.google.android.gms.tasks.CancellationTokenSource
import kotlin.coroutines.resume
import kotlinx.coroutines.suspendCancellableCoroutine

data class Fix(val lat: Double, val lng: Double, val accuracy: Float)

object LocationHelper {
    @SuppressLint("MissingPermission")
    suspend fun current(ctx: Context): Fix? = suspendCancellableCoroutine { cont ->
        try {
            val client = LocationServices.getFusedLocationProviderClient(ctx)
            val cts = CancellationTokenSource()
            client.getCurrentLocation(Priority.PRIORITY_HIGH_ACCURACY, cts.token)
                .addOnSuccessListener { loc ->
                    cont.resume(loc?.let { Fix(it.latitude, it.longitude, it.accuracy) })
                }
                .addOnFailureListener { cont.resume(null) }
            cont.invokeOnCancellation { cts.cancel() }
        } catch (_: Exception) {
            if (cont.isActive) cont.resume(null)
        }
    }
}
