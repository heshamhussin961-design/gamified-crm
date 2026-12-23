import type { Row } from "./domain";

export function canOpen(role: string, screen: string) {
  const management = ["owner", "admin", "manager"].includes(role);
  const sales = management || ["sales_agent", "telesales"].includes(role);
  switch (screen) {
    case "profile": return true;
    case "notifications": return sales || role === "accountant";
    case "reports": return management;
    case "accounts": return management || role === "accountant";
    case "leads":
    case "lead":
    case "add":
    case "projects":
    case "project": return sales;
    default: return false;
  }
}

export function homeTab(role: string) {
  return canOpen(role, "leads") ? "leads" : canOpen(role, "accounts") ? "accounts" : "profile";
}

export const periods = [7, 30, 90, 365] as const;
export type Days = (typeof periods)[number];
export const reportPath = (days: Days) => "/api/reports/master?days=" + days;

// Preserve Dubai calendar dates as returned by the server regardless of phone timezone.
export function reportValues(data: Row | null, days: Days) {
  if (!data || data.period_days !== days) return null;
  const { period_start, period_end, leads, financial: f } = data;
  if (![period_start, period_end].every(v => /^\d{4}-\d{2}-\d{2}$/.test(v)) || period_start > period_end) return null;
  const numbers = [leads?.total, f?.deals, f?.sales_total, f?.commission_total,
    f?.revenue_total, f?.expense_total, f?.net_profit];
  if (!numbers.every(Number.isFinite)) return null;
  return [period_start, period_end, ...numbers];
}

export function pageResult(data: Row, requested: number, offset: boolean) {
  // /leads can restart on page 1 after reassignment. The catalogue uses an offset.
  const actual = !offset && Number.isInteger(data.page) && data.page > 0
    ? Number(data.page) : requested;
  const size = !offset && Number(data.per_page) > 0 ? Number(data.per_page) : 20;
  const total = Number(data.total) || 0;
  return {
    replace: actual === 1 || actual !== requested,
    next: actual + 1,
    more: data.has_more ?? actual * size < total,
    total,
  };
}
