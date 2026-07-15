package com.alsaeb.crm.data

import com.alsaeb.crm.BuildConfig
import com.squareup.moshi.Moshi
import com.squareup.moshi.kotlin.reflect.KotlinJsonAdapterFactory
import okhttp3.Authenticator
import okhttp3.Interceptor
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import retrofit2.Retrofit
import retrofit2.converter.moshi.MoshiConverterFactory
import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.PATCH
import retrofit2.http.POST
import retrofit2.http.Path
import retrofit2.http.Query
import java.util.concurrent.TimeUnit

interface FlaskApi {
    @GET("/api/config") suspend fun config(): Config
    @GET("/api/me") suspend fun me(): MeResp
    @PATCH("/api/me/profile") suspend fun updateProfile(@Body body: ProfileUpdateReq): SimpleResp
    @GET("/api/leads") suspend fun leads(@Query("per_page") perPage: Int = 50): LeadsResp
    @POST("/api/leads") suspend fun createLead(@Body b: CreateLeadReq): SimpleResp
    @GET("/api/listings") suspend fun listings(@Query("per_page") perPage: Int = 60): ListingsResp
    @GET("/api/offplan") suspend fun offplan(): ProjectsResp
    @GET("/api/attendance/status") suspend fun attStatus(): AttStatusResp
    @POST("/api/attendance/checkin") suspend fun checkin(@Body body: CheckinReq): SimpleResp
    @POST("/api/attendance/checkout") suspend fun checkout(): SimpleResp

    @GET("/api/leads/{id}/notes") suspend fun notes(@Path("id") id: String): NotesResp
    @POST("/api/leads/{id}/notes") suspend fun addNote(@Path("id") id: String, @Body b: AddNoteReq): SimpleResp
    @PATCH("/api/leads/{id}/status") suspend fun setStatus(@Path("id") id: String, @Body b: StatusReq): SimpleResp
    @POST("/api/actions/call") suspend fun logCall(@Body b: CallReq): SimpleResp
    @POST("/api/actions/whatsapp") suspend fun logWhatsapp(@Body b: WaReq): SimpleResp
    @GET("/api/my/notifications") suspend fun myNotifications(@Query("since") since: String?, @Query("limit") limit: Int = 20): NotifResp
    @POST("/api/me/push-token") suspend fun pushToken(@Body b: PushTokenReq): SimpleResp
    @GET("/api/quests") suspend fun quests(@Query("status") status: String = "pending"): QuestsResp
    @POST("/api/quests") suspend fun createQuest(@Body b: CreateQuestReq): SimpleResp
    @POST("/api/quests/{id}/complete") suspend fun completeQuest(@Path("id") id: String): SimpleResp

    @GET("/api/partnerships/my") suspend fun ptMy(): PartnershipMyResp
    @GET("/api/partnerships/colleagues") suspend fun ptColleagues(): ColleaguesResp
    @POST("/api/partnerships/invite") suspend fun ptInvite(@Body b: InviteReq): SimpleResp
    @POST("/api/partnerships/{id}/accept") suspend fun ptAccept(@Path("id") id: String): SimpleResp
    @POST("/api/partnerships/{id}/reject") suspend fun ptReject(@Path("id") id: String): SimpleResp
    @POST("/api/partnerships/{id}/end") suspend fun ptEnd(@Path("id") id: String): SimpleResp
    @GET("/api/partnerships/shared-leads") suspend fun ptSharedLeads(): SharedLeadsResp
    @POST("/api/partnerships/share-lead") suspend fun ptShareLead(@Body b: ShareLeadReq): SimpleResp
    @POST("/api/partnerships/unshare-lead") suspend fun ptUnshareLead(@Body b: ShareLeadReq): SimpleResp

    @GET("/api/me/commissions") suspend fun meCommissions(): MeCommissionsResp
}

object Network {
    val moshi: Moshi = Moshi.Builder().add(KotlinJsonAdapterFactory()).build()
    private val JSON = "application/json; charset=utf-8".toMediaType()
    private val refreshLock = Any()

    /** عميل بسيط بدون auth — لنداءات Supabase (دخول/تجديد) لتجنّب الـrecursion */
    val plainClient: OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(20, TimeUnit.SECONDS)
        .readTimeout(30, TimeUnit.SECONDS)
        .build()

    private fun jq(s: String) = "\"" + s.replace("\\", "\\\\").replace("\"", "\\\"") + "\""

    /** يجدّد توكن الدخول عن طريق refresh_token (متزامن). يرجّع التوكن الجديد أو null. */
    fun refreshSync(): String? {
        val url = Session.supabaseUrl ?: return null
        val key = Session.supabaseKey ?: return null
        val rt = Session.refreshToken ?: return null
        return try {
            val body = ("{\"refresh_token\":" + jq(rt) + "}").toRequestBody(JSON)
            val req = Request.Builder()
                .url("$url/auth/v1/token?grant_type=refresh_token")
                .addHeader("apikey", key).addHeader("Content-Type", "application/json")
                .post(body).build()
            plainClient.newCall(req).execute().use { resp ->
                val raw = resp.body?.string() ?: return null
                val parsed = moshi.adapter(LoginResp::class.java).fromJson(raw)
                val at = parsed?.access_token ?: return null
                Session.token = at
                parsed.refresh_token?.let { Session.refreshToken = it }
                at
            }
        } catch (e: Exception) { null }
    }

    private val authInterceptor = Interceptor { chain ->
        val b = chain.request().newBuilder()
            .header("X-Requested-With", "AlSaebMobile")
            .header("Accept", "application/json")
        Session.token?.let { if (it.isNotBlank()) b.header("Authorization", "Bearer $it") }
        chain.proceed(b.build())
    }

    private fun responseCount(r: Response): Int {
        var n = 1; var p = r.priorResponse
        while (p != null) { n++; p = p.priorResponse }
        return n
    }

    /** عند 401: يجدّد التوكن ويعيد المحاولة تلقائياً — فالموظف يفضل داخل */
    private val tokenAuthenticator = Authenticator { _, response ->
        if (responseCount(response) >= 2) return@Authenticator null
        synchronized(refreshLock) {
            val current = Session.token
            val sentAuth = response.request.header("Authorization")
            val newTok = if (!current.isNullOrBlank() && sentAuth != "Bearer $current") current else refreshSync()
            if (newTok.isNullOrBlank()) return@Authenticator null
            response.request.newBuilder().header("Authorization", "Bearer $newTok").build()
        }
    }

    val okhttp: OkHttpClient = OkHttpClient.Builder()
        .addInterceptor(authInterceptor)
        .authenticator(tokenAuthenticator)
        .connectTimeout(20, TimeUnit.SECONDS)
        .readTimeout(30, TimeUnit.SECONDS)
        .build()

    val api: FlaskApi = Retrofit.Builder()
        .baseUrl(BuildConfig.BASE_URL)
        .client(okhttp)
        .addConverterFactory(MoshiConverterFactory.create(moshi))
        .build()
        .create(FlaskApi::class.java)
}
