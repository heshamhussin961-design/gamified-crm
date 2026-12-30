export type Language = "ar" | "en";
export type Row = Record<string, any>;
export const ORIGIN = "https://al-saeb-crm.online";
export const DEMO = process.env.EXPO_PUBLIC_DEMO_MODE === "1";
export const statuses: Record<string, [string, string]> = {
  new: ["جديد", "New"],
  contacted: ["تم التواصل", "Contacted"],
  interested: ["مهتم", "Interested"],
  meeting_set: ["موعد معاينة", "Meeting set"],
  negotiation: ["تفاوض", "Negotiation"],
  closed_won: ["صفقة ناجحة", "Won"],
  closed_lost: ["صفقة غير مكتملة", "Lost"],
  rejected: ["رافض التواصل", "Do not contact"],
  no_answer: ["لم يرد", "No answer"],
  hot: ["اهتمام مرتفع", "High interest"],
};
export const regions: [string, string][] = [
  ["Dubai", "دبي"],
  ["Abu Dhabi", "أبوظبي"],
  ["Sharjah", "الشارقة"],
  ["Ajman", "عجمان"],
  ["Ras Al Khaimah", "رأس الخيمة"],
  ["Umm Al Quwain", "أم القيوين"],
  ["Fujairah", "الفجيرة"],
];
export const text = (language: Language, ar: string, en: string) =>
  language === "ar" ? ar : en;
export const nameOf = (row: Row, key: string, language: Language) =>
  String(
    language === "ar" ? row[key + "_ar"] || row[key] || "—" : row[key] || "—",
  );
export const statusOf = (value: string, language: Language) =>
  statuses[value]?.[language === "ar" ? 0 : 1] ||
  text(language, "غير محدد", "Not specified");
export function money(value: unknown, language: Language) {
  const n = Number(value);
  return value !== null && value !== undefined && Number.isFinite(n) && n > 0
    ? new Intl.NumberFormat(language === "ar" ? "ar-AE" : "en-AE", {
        style: "currency",
        currency: "AED",
        maximumFractionDigits: 0,
      }).format(n)
    : text(language, "السعر غير متاح", "Price unavailable");
}
export function dateText(value: unknown, language: Language) {
  if (!value) return "—";
  const d = new Date(String(value));
  return Number.isFinite(d.getTime())
    ? new Intl.DateTimeFormat(language === "ar" ? "ar-AE" : "en-GB", {
        dateStyle: "medium",
      }).format(d)
    : "—";
}
export function query(values: Record<string, unknown>) {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(values))
    if (v !== "" && v !== null && v !== undefined) p.set(k, String(v));
  return p.toString();
}
export function apiUrl(path: string) {
  if (!path.startsWith("/api/") || path.includes("\\") || /[\r\n]/.test(path))
    throw new Error("Invalid API route");
  const u = new URL(path, ORIGIN);
  if (u.origin !== ORIGIN || !u.pathname.startsWith("/api/"))
    throw new Error("Invalid API origin");
  return u.href;
}
export function safeLink(value: unknown): string | undefined {
  if (typeof value !== "string") return;
  try {
    const u = new URL(value, ORIGIN);
    if (u.protocol === "https:" && !u.username && !u.password) return u.href;
  } catch {
    return;
  }
}
export function phoneLink(value: unknown): string | undefined {
  const v = String(value || "").trim();
  if (!/^\+?[\d\s()-]{7,22}$/.test(v)) return;
  return "tel:" + v.replace(/[^\d+]/g, "");
}
export function projectSection(
  project: Row,
  section: string,
  language: Language,
) {
  const fresh =
    !!project.source_hash &&
    project.source_hash === project.translation_source_hash;
  if (language === "ar" && fresh && project.arabic?.[section] !== undefined)
    return project.arabic[section];
  return project.original?.sections?.[section]?.data;
}
export function joinUnique(previous: Row[], next: Row[]) {
  const map = new Map(previous.map((r) => [r.id, r]));
  for (const r of next) map.set(r.id, r);
  return [...map.values()];
}
export class ApiError extends Error {
  constructor(
    public status: number,
    public code = "",
    message = "",
  ) {
    super(message || code || `HTTP ${status}`);
  }
}
export function friendlyError(error: unknown, language: Language) {
  if (error instanceof ApiError) {
    if (error.status === 401)
      return text(
        language,
        "الجلسة انتهت؛ سجّل دخولك من جديد",
        "Your session expired. Please sign in again.",
      );
    if (error.status === 403)
      return text(
        language,
        "حسابك غير مسموح له بالإجراء ده",
        "Your account does not have permission for this action.",
      );
    if (error.status === 429)
      return text(
        language,
        "طلبات كثيرة؛ انتظر قليلًا ثم جرّب",
        "Too many requests. Please wait and try again.",
      );
    if (error.status === 400)
      return text(
        language,
        "تعذر حفظ البيانات؛ راجع القيم والحالة المطلوبة",
        "Could not save. Check the values and requested status.",
      );
    if (error.status === 404)
      return text(
        language,
        "السجل غير موجود أو لم يعد متاحًا",
        "This record is no longer available.",
      );
  }
  return text(
    language,
    "تعذر تأكيد النتيجة. راجع الاتصال وحدّث الصفحة قبل إعادة الحفظ",
    "Could not confirm the result. Check your connection and refresh before saving again.",
  );
}
