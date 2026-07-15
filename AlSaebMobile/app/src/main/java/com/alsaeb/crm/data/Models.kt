package com.alsaeb.crm.data

import com.squareup.moshi.JsonClass

// ---------- Config / Auth ----------
@JsonClass(generateAdapter = true)
data class Config(val supabase_url: String?, val supabase_anon_key: String?)

@JsonClass(generateAdapter = true)
data class LoginResp(
    val access_token: String?,
    val refresh_token: String?,
    val error_description: String?,
    val msg: String?,
    val error: String?
)

// ---------- Employee / Profile ----------
@JsonClass(generateAdapter = true)
data class Employee(
    val id: String?,
    val full_name: String?,
    val email: String?,
    val role: String?,
    val avatar_url: String?,
    val level: Int?,
    val title: String?,
    val total_xp: Int?,
    val current_xp: Int?,
    val total_deals: Int?,
    val total_calls: Int?,
    val total_messages: Int?,
    val syb_coins: Int?,
    val daily_streak: Int?
)

@JsonClass(generateAdapter = true)
data class MeResp(val employee: Employee?)

@JsonClass(generateAdapter = true)
data class ProfileUpdateReq(
    val full_name: String? = null,
    val avatar: String? = null,
    val password: String? = null
)

// ---------- Leads ----------
@JsonClass(generateAdapter = true)
data class Lead(
    val id: String?,
    val name: String?,
    val phone: String?,
    val email: String?,
    val status: String?,
    val source: String?,
    val quality: String?,
    val created_at: String?
)

@JsonClass(generateAdapter = true)
data class LeadsData(val leads: List<Lead>?, val total: Int?)

@JsonClass(generateAdapter = true)
data class LeadsResp(val data: LeadsData?)

@JsonClass(generateAdapter = true)
data class CreateLeadReq(
    val name: String,
    val phone: String,
    val email: String? = null,
    val source: String? = "mobile",
    val notes: String? = null
)

// ---------- Real estate ----------
@JsonClass(generateAdapter = true)
data class Listing(
    val id: String?,
    val title: String?,
    val price: Double?,
    val currency: String?,
    val location: String?,
    val city: String?,
    val district: String?,
    val bedrooms: Int?,
    val bathrooms: Int?,
    val area_sqft: Double?,
    val status: String?,
    val listing_type: String?,
    val property_type: String?,
    val images: List<String>?
)

@JsonClass(generateAdapter = true)
data class ListingsData(val listings: List<Listing>?)

@JsonClass(generateAdapter = true)
data class ListingsResp(val data: ListingsData?)

@JsonClass(generateAdapter = true)
data class Project(
    val id: String?,
    val name: String?,
    val developer: String?,
    val location: String?,
    val price_from: Double?,
    val status: String?,
    val total_units: Int?,
    val images: List<String>?
)

@JsonClass(generateAdapter = true)
data class ProjectsData(val projects: List<Project>?)

@JsonClass(generateAdapter = true)
data class ProjectsResp(val data: ProjectsData?)

// ---------- Attendance ----------
@JsonClass(generateAdapter = true)
data class AttRecord(
    val check_in: String?,
    val check_out: String?,
    val status: String?,
    val location_status: String?,
    val gps_distance_m: Double?
)

@JsonClass(generateAdapter = true)
data class AttStatusData(val status: String?, val record: AttRecord?)

@JsonClass(generateAdapter = true)
data class AttStatusResp(val data: AttStatusData?)

@JsonClass(generateAdapter = true)
data class CheckinReq(val latitude: Double?, val longitude: Double?, val accuracy: Float?)

// ---------- Lead notes / actions ----------
@JsonClass(generateAdapter = true)
data class NoteEmp(val full_name: String?)

@JsonClass(generateAdapter = true)
data class Note(
    val id: String?,
    val note_text: String?,
    val content: String?,
    val is_pinned: Boolean?,
    val created_at: String?,
    val employees: NoteEmp?
)

@JsonClass(generateAdapter = true)
data class NotesData(val notes: List<Note>?)

@JsonClass(generateAdapter = true)
data class NotesResp(val data: NotesData?)

@JsonClass(generateAdapter = true)
data class AddNoteReq(val note_text: String)

@JsonClass(generateAdapter = true)
data class StatusReq(val status: String, val reason: String? = null)

@JsonClass(generateAdapter = true)
data class CallReq(val lead_id: String, val outcome: String? = null, val duration_seconds: Int = 0)

@JsonClass(generateAdapter = true)
data class WaReq(val lead_id: String, val message: String? = null)

// ---------- Notifications ----------
@JsonClass(generateAdapter = true)
data class NotifEvent(
    val id: String?,
    val title: String?,
    val message: String?,
    val icon: String?,
    val created_at: String?
)

@JsonClass(generateAdapter = true)
data class NotifData(val events: List<NotifEvent>?, val server_time: String?)

@JsonClass(generateAdapter = true)
data class NotifResp(val data: NotifData?)

@JsonClass(generateAdapter = true)
data class PushTokenReq(val token: String, val platform: String = "android")

// ---------- Daily tasks / quests ----------
@JsonClass(generateAdapter = true)
data class QuestLead(val name: String?, val phone: String?)

@JsonClass(generateAdapter = true)
data class Quest(
    val id: String?,
    val title: String?,
    val description: String?,
    val task_description: String?,
    val type: String?,
    val task_type: String?,
    val status: String?,
    val priority: Int?,
    val due_at: String?,
    val xp_reward: Int?,
    val leads: QuestLead?
)

@JsonClass(generateAdapter = true)
data class QuestsResp(val quests: List<Quest>?)

@JsonClass(generateAdapter = true)
data class CreateQuestReq(val title: String, val description: String? = null)

// ---------- Generic ----------
@JsonClass(generateAdapter = true)
data class SimpleResp(val status: String?, val message: String?)

// ---------- Partnerships ----------
@JsonClass(generateAdapter = true)
data class Partnership(
    val id: String?,
    val requester_id: String?,
    val partner_id: String?,
    val status: String?,
    val requester_share: Double?,
    val partner_share: Double?,
    val share_all: Boolean?,
    val requester: Employee?
)

@JsonClass(generateAdapter = true)
data class PartnershipMyData(
    val partnership: Partnership?,
    val partner: Employee?,
    val incoming: List<Partnership>?,
    val shared_count: Int?,
    val i_am: String?
)

@JsonClass(generateAdapter = true)
data class PartnershipMyResp(val data: PartnershipMyData?)

@JsonClass(generateAdapter = true)
data class Colleague(val id: String?, val full_name: String?, val email: String?, val role: String?)

@JsonClass(generateAdapter = true)
data class ColleaguesData(val colleagues: List<Colleague>?)

@JsonClass(generateAdapter = true)
data class ColleaguesResp(val data: ColleaguesData?)

@JsonClass(generateAdapter = true)
data class SharedLeadsData(val leads: List<Lead>?, val share_all: Boolean?)

@JsonClass(generateAdapter = true)
data class SharedLeadsResp(val data: SharedLeadsData?)

@JsonClass(generateAdapter = true)
data class InviteReq(val partner_id: String, val requester_share: Double, val partner_share: Double, val share_all: Boolean)

@JsonClass(generateAdapter = true)
data class ShareLeadReq(val lead_id: String)

// ---------- My commissions ----------
@JsonClass(generateAdapter = true)
data class MeCommissions(val my_deals: Double?, val as_partner: Double?, val total: Double?)

@JsonClass(generateAdapter = true)
data class MeCommissionsResp(val data: MeCommissions?)
