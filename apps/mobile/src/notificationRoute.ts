import { ORIGIN } from "./domain";
const uuid = /^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i;
export function notificationRoute(
  data: Record<string, unknown>,
  employeeId: string,
): { kind: string; id?: string } | undefined {
  if (data.employee_id && data.employee_id !== employeeId) return;
  const direct = data.lead_id;
  if (typeof direct === "string" && uuid.test(direct))
    return { kind: "lead", id: direct };
  if (typeof data.url !== "string" || data.url.includes("\\"))
    return { kind: "notifications" };
  try {
    const u = new URL(data.url, ORIGIN);
    if (u.origin !== ORIGIN) return;
    const id = u.hash.startsWith("#lead-")
      ? u.hash.slice(6)
      : u.searchParams.get("lead_id");
    if (id && uuid.test(id)) return { kind: "lead", id };
    if (
      ["/agent", "/admin", "/app/", "/app/leads", "/notifications"].includes(
        u.pathname,
      )
    )
      return { kind: "notifications" };
  } catch {
    return;
  }
}
