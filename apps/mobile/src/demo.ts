import { ApiError, Row } from "./domain";
// Explicitly labelled, isolated preview data. No production IDs, passwords or customer records.
export const demoEmployee = {
  id: "preview-staff",
  full_name: "Omar Ahmed",
  email: "omar@example.invalid",
  phone: "",
  role: "sales_agent",
  job_title: "Property consultant",
  level: 3,
  total_xp: 420,
};
const leads: Row[] = [
  {
    id: "preview-1",
    name: "Sara Morgan",
    status: "new",
    preferred_location: "Dubai Marina",
    budget: 1800000,
    source: "meta",
    created_at: "2026-11-13T06:30:00Z",
    phone: "",
    notes: "Looking for a two-bedroom home.",
  },
  {
    id: "preview-2",
    name: "Adam Khalil",
    status: "interested",
    preferred_location: "Business Bay",
    budget: 2300000,
    source: "website",
    created_at: "2026-11-13T05:45:00Z",
    phone: "",
  },
  {
    id: "preview-3",
    name: "Lina Hassan",
    status: "no_answer",
    preferred_location: "Yas Island",
    budget: 1200000,
    source: "meta",
    created_at: "2026-11-12T14:00:00Z",
    phone: "",
  },
];
const projects: Row[] = [
  {
    id: "preview-project-1",
    name: "Harbour Residences",
    name_ar: "هاربر ريزيدنسز",
    developer: "Preview Developments",
    developer_ar: "شركة التطوير التجريبية",
    location: "Dubai Marina",
    location_ar: "دبي مارينا",
    source_region: "Dubai",
    price_from: 1800000,
    source_sale_status: "on_sale",
    handover_date: "2028-06-30",
    images: [],
    source_synced_at: "2026-11-13",
    source_hash: "demo",
    translation_source_hash: "demo",
    arabic: {
      project: {
        description:
          "مشروع تجريبي لعرض تصميم التطبيق فقط. الصور والبيانات الحقيقية تظهر بعد تسجيل الدخول.",
      },
    },
    original: {
      sections: {
        project: {
          data: {
            description:
              "A sample project for the app preview. Actual projects and files load after staff sign-in.",
          },
        },
      },
    },
    download_files: [],
  },
  {
    id: "preview-project-2",
    name: "Garden Vista",
    name_ar: "جاردن فيستا",
    developer: "Preview Developments",
    developer_ar: "شركة التطوير التجريبية",
    location: "Yas Island",
    location_ar: "جزيرة ياس",
    source_region: "Abu Dhabi",
    price_from: 1250000,
    source_sale_status: "on_sale",
    handover_date: "2027-12-31",
    images: [],
    download_files: [],
  },
];
export async function demoApi(
  path: string,
  body?: any,
  method?: string,
): Promise<any> {
  const u = new URL(path, "https://preview.invalid");
  if (u.pathname === "/api/me") return { employee: demoEmployee };
  if (u.pathname === "/api/me/profile") {
    Object.assign(demoEmployee, body);
    return { updated: Object.keys(body) };
  }
  if (u.pathname === "/api/lead-batches")
    return {
      enabled: true,
      runtime: { healthy: true },
      batches: [
        {
          id: "preview-batch",
          employee_id: "preview-staff",
          full_name: "Omar Ahmed",
          recorded: 12,
          total: 50,
        },
      ],
      batch_ids: ["preview-batch"],
    };
  if (u.pathname === "/api/leads") {
    if (body) {
      const row = {
        id: "preview-" + (leads.length + 1),
        ...body,
        status: "new",
        created_at: new Date().toISOString(),
      };
      leads.unshift(row);
      return { lead: row };
    }
    const q = (u.searchParams.get("search") || "").toLowerCase();
    const status = u.searchParams.get("status");
    const rows = leads.filter(
      (l) =>
        l.name.toLowerCase().includes(q) && (!status || l.status === status),
    );
    return { leads: rows, total: rows.length };
  }
  if (u.pathname.startsWith("/api/leads/")) {
    const id = u.pathname.split("/")[3];
    const l = leads.find((x) => x.id === id);
    if (!l) throw new ApiError(404);
    if (method === "PATCH" && u.pathname.endsWith("/status")) {
      l.status = body.status;
      return { status: l.status };
    }
    if (method === "POST" && u.pathname.endsWith("/notes")) {
      l.notes = body.note_text;
      return { ok: true };
    }
    return {
      lead: l,
      notes: l.notes ? [{ id: "preview-note", note_text: l.notes }] : [],
      actions: [],
    };
  }
  if (u.pathname === "/api/offplan/catalog/developers")
    return {
      developers: [
        {
          id: "preview-developer",
          name: "Preview Developments",
          name_ar: "شركة التطوير التجريبية",
        },
      ],
    };
  if (u.pathname === "/api/offplan/catalog") {
    const q = (u.searchParams.get("q") || "").toLowerCase();
    const region = u.searchParams.get("region");
    const rows = projects.filter(
      (p) =>
        (p.name + p.name_ar).toLowerCase().includes(q) &&
        (!region || p.source_region === region),
    );
    return { projects: rows, total: rows.length, has_more: false };
  }
  if (u.pathname.startsWith("/api/offplan/catalog/"))
    return {
      project: projects.find((p) => p.id === u.pathname.split("/").pop()),
    };
  throw new ApiError(404);
}
