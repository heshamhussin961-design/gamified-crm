import { Language } from "./domain";

// Source payloads also contain media dimensions and importer state. These are
// not project facts; photos and downloadable files have their own controls.
const hidden = new Set([
  "id",
  "uuid",
  "external_id",
  "building_id",
  "building_ids",
  "file",
  "url",
  "image",
  "images",
  "icon",
  "logo",
  "cover_image",
  "source_url",
  "metadata",
  "resource",
  "created",
  "modified",
  "next",
  "previous",
  "latitude",
  "longitude",
  "general_plan",
  "has_chessboard",
  "is_recommended",
  "is_dubai_project",
  "is_partner_project",
  "fetch_error",
  "fetched_at",
  "match_source",
  "handover_source",
  "registry_url",
]);
const priority = [
  "overview",
  "short_description",
  "description",
  "name",
  "sale_status",
  "construction_start_date",
  "construction_end_date",
  "amenities",
  "inventories",
  "steps",
  "results",
];

export function displayProjectValue(value: unknown, depth = 0): any {
  if (depth > 10 || value == null || value === "") return undefined;
  if (typeof value === "string") {
    if (/^https?:\/\//i.test(value)) return undefined;
    return (
      value
        .replace(/<[^>]+>/g, "")
        .replace(/#{2,}/g, "")
        .trim() || undefined
    );
  }
  if (typeof value !== "object") return value;
  if (Array.isArray(value)) {
    const list = value
      .map((v) => displayProjectValue(v, depth + 1))
      .filter((v) => v !== undefined);
    return list.length ? list : undefined;
  }
  const obj = value as Record<string, unknown>;
  if (obj.amenity && typeof obj.amenity === "object")
    return displayProjectValue(obj.amenity, depth + 1);
  const result = Object.fromEntries(
    Object.entries(obj)
      .filter(([k]) => !hidden.has(k))
      .sort(([a], [b]) => {
        const score = (s: string) =>
          priority.includes(s) ? priority.indexOf(s) : 99;
        return score(a) - score(b);
      })
      .map(([k, v]) => [k, displayProjectValue(v, depth + 1)])
      .filter(([, v]) => v !== undefined),
  );
  return Object.keys(result).length ? result : undefined;
}

export const projectLabels: Record<string, [string, string]> = {
  overview: ["نظرة عامة", "Overview"],
  description: ["الوصف", "Description"],
  short_description: ["ملخص", "Summary"],
  name: ["الاسم", "Name"],
  developer: ["المطور", "Developer"],
  district: ["المنطقة", "District"],
  construction_start_date: ["بداية الإنشاء", "Construction starts"],
  construction_end_date: ["نهاية الإنشاء", "Construction ends"],
  amenities: ["المرافق", "Amenities"],
  inventories: ["أنواع الوحدات", "Unit types"],
  unit_types: ["أنواع العقارات", "Property types"],
  furnishing: ["التأثيث", "Furnishing"],
  floors: ["الطوابق", "Floors"],
  floor: ["الطابق", "Floor"],
  floor_label: ["الطابق", "Floor"],
  size: ["المساحة بالقدم المربع", "Area (sq ft)"],
  from_size: ["المساحة من (قدم مربع)", "Area from (sq ft)"],
  total_area: ["المساحة الإجمالية", "Total area"],
  price: ["السعر بالدرهم", "Price (AED)"],
  min_price: ["أقل سعر بالدرهم", "Minimum price (AED)"],
  price_per_area: ["درهم لكل قدم مربع", "AED per sq ft"],
  total_units: ["إجمالي الوحدات", "Total units"],
  sold_units: ["الوحدات المباعة", "Sold units"],
  bedrooms: ["غرف النوم", "Bedrooms"],
  sale_status: ["حالة البيع", "Sales status"],
  status: ["الحالة", "Status"],
  unit_type: ["نوع الوحدة", "Unit type"],
  type: ["النوع", "Type"],
  results: ["البيانات", "Details"],
  count: ["العدد", "Count"],
  steps: ["الأقساط", "Instalments"],
  amount: ["المبلغ", "Amount"],
  percentage: ["النسبة", "Percentage"],
  date: ["التاريخ", "Date"],
  stage_type: ["مرحلة السداد", "Payment stage"],
  parent_step: ["القسط الرئيسي", "Parent instalment"],
  has_post_handover: ["سداد بعد التسليم", "Post-handover payments"],
  post_handover: ["بعد التسليم", "Post handover"],
  label: ["البيان", "Label"],
  title: ["العنوان", "Title"],
  text: ["التفاصيل", "Details"],
  value: ["القيمة", "Value"],
  layout: ["مخطط الوحدة", "Unit layout"],
  layout_type: ["نوع المخطط", "Layout type"],
  service_charge: ["رسوم الخدمة", "Service charge"],
  resale_conditions: ["شروط إعادة البيع", "Resale conditions"],
  deposit_description: ["الدفعة المقدمة", "Deposit"],
  main_office: ["المكتب الرئيسي", "Head office"],
  address: ["العنوان", "Address"],
  working_hours: ["ساعات العمل", "Working hours"],
  days: ["الأيام", "Days"],
  time_range: ["الوقت", "Time"],
  property_class: ["فئة العقار", "Property class"],
  dld_legality: ["بيانات السجل العقاري", "Property registry"],
  escrow_account: ["حساب الضمان", "Escrow account"],
  escrow: ["حساب الضمان", "Escrow account"],
  is_branded_project: ["مشروع بعلامة تجارية", "Branded project"],
  readiness_progress: ["نسبة الإنجاز", "Construction progress"],
};

export function projectFieldLabel(
  key: string,
  language: Language,
  sourceLabels: Record<string, string> = {},
) {
  return (
    projectLabels[key]?.[language === "ar" ? 0 : 1] ||
    (language === "ar"
      ? sourceLabels[key] || "تفاصيل إضافية"
      : key.replace(/_/g, " "))
  );
}
