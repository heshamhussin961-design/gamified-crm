package com.alsaeb.crm.data

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import retrofit2.HttpException

object Repo {
    private val JSON = "application/json; charset=utf-8".toMediaType()

    /** يطلّع رسالة الخطأ من رد السيرفر (message) لو موجودة */
    private fun errMsg(t: Throwable, fallback: String): String {
        if (t is HttpException) {
            try {
                val raw = t.response()?.errorBody()?.string() ?: return fallback
                val adapter = Network.moshi.adapter(SimpleResp::class.java)
                return adapter.fromJson(raw)?.message ?: fallback
            } catch (_: Exception) { return fallback }
        }
        return t.message ?: fallback
    }

    /** تسجيل الدخول: config → Supabase token → خزّن التوكن */
    suspend fun login(email: String, password: String): Result<Unit> = withContext(Dispatchers.IO) {
        try {
            val cfg = Network.api.config()
            val url = cfg.supabase_url?.trimEnd('/') ?: return@withContext Result.failure(Exception("تعذّر جلب إعدادات السيرفر"))
            val key = cfg.supabase_anon_key ?: return@withContext Result.failure(Exception("مفتاح المصادقة غير متاح"))
            Session.supabaseUrl = url; Session.supabaseKey = key

            val bodyJson = """{"email":${quote(email)},"password":${quote(password)}}"""
            val req = Request.Builder()
                .url("$url/auth/v1/token?grant_type=password")
                .addHeader("apikey", key)
                .addHeader("Content-Type", "application/json")
                .post(bodyJson.toRequestBody(JSON))
                .build()
            Network.plainClient.newCall(req).execute().use { resp ->
                val raw = resp.body?.string() ?: ""
                val parsed = Network.moshi.adapter(LoginResp::class.java).fromJson(raw)
                if (!resp.isSuccessful || parsed?.access_token.isNullOrBlank()) {
                    val m = parsed?.error_description ?: parsed?.msg ?: parsed?.error ?: "بيانات الدخول غير صحيحة"
                    return@withContext Result.failure(Exception(m))
                }
                Session.token = parsed!!.access_token
                Session.refreshToken = parsed.refresh_token
                Result.success(Unit)
            }
        } catch (t: Throwable) {
            Result.failure(Exception(errMsg(t, "تعذّر الاتصال بالسيرفر")))
        }
    }

    private fun quote(s: String): String =
        "\"" + s.replace("\\", "\\\\").replace("\"", "\\\"") + "\""

    suspend fun me(): Result<Employee> = call("تعذّر تحميل الملف") { Network.api.me().employee!! }

    suspend fun updateProfile(name: String?, avatar: String?, password: String?): Result<Unit> =
        call("فشل الحفظ") { Network.api.updateProfile(ProfileUpdateReq(name, avatar, password)); Unit }

    suspend fun leads(): Result<List<Lead>> = call("تعذّر تحميل الليدز") { Network.api.leads().data?.leads ?: emptyList() }

    suspend fun createLead(name: String, phone: String, email: String?, notes: String?): Result<Unit> =
        call("فشل إضافة الليد") { Network.api.createLead(CreateLeadReq(name.trim(), phone.trim(), email?.trim()?.ifBlank { null }, "mobile", notes?.trim()?.ifBlank { null })); Unit }

    suspend fun listings(): Result<List<Listing>> = call("تعذّر تحميل العقارات") { Network.api.listings().data?.listings ?: emptyList() }

    suspend fun offplan(): Result<List<Project>> = call("تعذّر تحميل المشاريع") { Network.api.offplan().data?.projects ?: emptyList() }

    suspend fun attStatus(): Result<AttStatusData> = call("تعذّر تحميل حالة الحضور") { Network.api.attStatus().data ?: AttStatusData("not_checked_in", null) }

    suspend fun checkin(lat: Double?, lng: Double?, acc: Float?): Result<Unit> =
        call("فشل تسجيل الحضور") { Network.api.checkin(CheckinReq(lat, lng, acc)); Unit }

    suspend fun checkout(): Result<Unit> = call("فشل تسجيل الانصراف") { Network.api.checkout(); Unit }

    suspend fun notes(leadId: String): Result<List<Note>> = call("تعذّر تحميل الملاحظات") { Network.api.notes(leadId).data?.notes ?: emptyList() }

    suspend fun addNote(leadId: String, text: String): Result<Unit> = call("فشل حفظ الملاحظة") { Network.api.addNote(leadId, AddNoteReq(text)); Unit }

    suspend fun setStatus(leadId: String, status: String): Result<Unit> = call("فشل تغيير الحالة") { Network.api.setStatus(leadId, StatusReq(status, "من تطبيق الموبايل")); Unit }

    suspend fun logCall(leadId: String, outcome: String?) = call("") { Network.api.logCall(CallReq(leadId, outcome)); Unit }

    suspend fun logWhatsapp(leadId: String) = call("") { Network.api.logWhatsapp(WaReq(leadId)); Unit }

    suspend fun notifications(since: String?): Result<NotifData> = call("") { Network.api.myNotifications(since).data ?: NotifData(emptyList(), null) }

    suspend fun registerPushToken(token: String): Result<Unit> = call("") { Network.api.pushToken(PushTokenReq(token)); Unit }

    suspend fun quests(status: String): Result<List<Quest>> = call("تعذّر تحميل المهام") { Network.api.quests(status).quests ?: emptyList() }

    suspend fun completeQuest(id: String): Result<Unit> = call("فشل إكمال المهمة") { Network.api.completeQuest(id); Unit }

    suspend fun createQuest(title: String, description: String?): Result<Unit> =
        call("فشل إضافة المهمة") { Network.api.createQuest(CreateQuestReq(title.trim(), description?.trim()?.ifBlank { null })); Unit }

    suspend fun ptMy(): Result<PartnershipMyData> = call("تعذّر تحميل الشراكة") { Network.api.ptMy().data ?: PartnershipMyData(null, null, emptyList(), 0, null) }
    suspend fun ptColleagues(): Result<List<Colleague>> = call("تعذّر تحميل الزملاء") { Network.api.ptColleagues().data?.colleagues ?: emptyList() }
    suspend fun ptInvite(partnerId: String, myShare: Double, partnerShare: Double, shareAll: Boolean): Result<Unit> = call("فشل إرسال الدعوة") { Network.api.ptInvite(InviteReq(partnerId, myShare, partnerShare, shareAll)); Unit }
    suspend fun ptAccept(id: String): Result<Unit> = call("فشل القبول") { Network.api.ptAccept(id); Unit }
    suspend fun ptReject(id: String): Result<Unit> = call("فشل الرفض") { Network.api.ptReject(id); Unit }
    suspend fun ptEnd(id: String): Result<Unit> = call("فشل الفسخ") { Network.api.ptEnd(id); Unit }
    suspend fun ptSharedLeads(): Result<SharedLeadsData> = call("تعذّر تحميل الليدز المشتركة") { Network.api.ptSharedLeads().data ?: SharedLeadsData(emptyList(), false) }
    suspend fun ptShareLead(leadId: String): Result<Unit> = call("فشل المشاركة") { Network.api.ptShareLead(ShareLeadReq(leadId)); Unit }
    suspend fun ptUnshareLead(leadId: String): Result<Unit> = call("فشل الإلغاء") { Network.api.ptUnshareLead(ShareLeadReq(leadId)); Unit }

    suspend fun meCommissions(): Result<MeCommissions> = call("") { Network.api.meCommissions().data ?: MeCommissions(0.0, 0.0, 0.0) }

    private suspend fun <T> call(fallback: String, block: suspend () -> T): Result<T> =
        withContext(Dispatchers.IO) {
            try { Result.success(block()) }
            catch (t: Throwable) { Result.failure(Exception(errMsg(t, fallback))) }
        }
}
