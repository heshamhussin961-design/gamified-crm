import { test } from "node:test";
import assert from "node:assert/strict";
import { canOpen, homeTab, reportPath, reportValues, pageResult } from "../src/workspace";

test("workspace permissions include notification targets and unknown roles", () => {
  for (const role of ["owner", "admin", "manager", "sales_agent", "telesales", "accountant", "unknown", ""]) {
    const manager = ["owner", "admin", "manager"].includes(role);
    const sales = manager || ["sales_agent", "telesales"].includes(role);
    for (const screen of ["leads", "projects", "lead", "project", "add"])
      assert.equal(canOpen(role, screen), sales, role + " " + screen);
    assert.equal(canOpen(role, "reports"), manager);
    assert.equal(canOpen(role, "accounts"), manager || role === "accountant");
    assert.equal(canOpen(role, "profile"), true);
    assert.equal(canOpen(role, "notifications"), sales || role === "accountant");
    assert.equal(canOpen(role, "other"), false);
    assert.equal(homeTab(role), sales ? "leads" : role === "accountant" ? "accounts" : "profile");
  }
});

test("same Dubai days and cash figures as the web without changing dates or missing values into zeros", () => {
  for (const days of [7, 30, 90, 365] as const)
    assert.equal(reportPath(days), "/api/reports/master?days=" + days);
  const data = { period_start: "2026-12-27", period_end: "2027-01-02", period_days: 7,
    financial: {deals: 2, sales_total: 60000, commission_total: 4000.05,
      revenue_total: 1000.1, expense_total: 0, net_profit: 1000.1}, leads: {total: 34} };
  assert.deepEqual(reportValues(data, 7), ["2026-12-27", "2027-01-02", 34, 2, 60000, 4000.05, 1000.1, 0, 1000.1]);
  assert.equal(reportValues(data, 30), null);
  assert.equal(reportValues({...data, leads: {}}, 7), null);
  assert.equal(reportValues({...data, financial: {deals: 0}}, 7), null);
});

test("server pagination recovery discards stale mobile rows and resumes at the next actual page", () => {
  assert.deepEqual(pageResult({page: 1, per_page: 20, total: 21}, 115, false),
    {replace: true, next: 2, more: true, total: 21});
  assert.deepEqual(pageResult({page: 1, total: 0}, 3, false),
    {replace: true, next: 2, more: false, total: 0});
  assert.deepEqual(pageResult({page: 2, per_page: 20, total: 40}, 2, false),
    {replace: false, next: 3, more: false, total: 40});
  assert.deepEqual(pageResult({has_more: true, total: 88, page: 1}, 3, true),
    {replace: false, next: 4, more: true, total: 88});
});
