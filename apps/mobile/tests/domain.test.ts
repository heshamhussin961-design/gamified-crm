import { test } from "node:test";
import assert from "node:assert/strict";
import {
  apiUrl,
  phoneLink,
  safeLink,
  query,
  projectSection,
  joinUnique,
  money,
  ApiError,
  friendlyError,
} from "../src/domain";
import { makeClient } from "../src/client";
test("bearer requests cannot leave the CRM API origin", () => {
  for (const p of [
    "https://evil.invalid/api/leads",
    "//evil.invalid/api/me",
    "/api/../../other",
    "/api/\\evil",
    "/api/me\n",
  ])
    assert.throws(() => apiUrl(p));
  assert.equal(
    apiUrl("/api/leads?search=a%26b"),
    "https://al-saeb-crm.online/api/leads?search=a%26b",
  );
});
test("safe actions reject active content, masked and injected phone numbers", () => {
  assert.equal(safeLink("javascript:alert(1)"), undefined);
  assert.equal(safeLink("https://a:b@example.com"), undefined);
  assert.equal(phoneLink("+971 50 123 4567"), "tel:+971501234567");
  assert.equal(phoneLink("+971*****67"), undefined);
  assert.equal(phoneLink("0501234;bad"), undefined);
});
test("Arabic descriptions use only current translations; original documents stay unchanged", () => {
  const p = {
    source_hash: "new",
    translation_source_hash: "old",
    arabic: { project: { description: "old" } },
    original: { sections: { project: { data: { description: "current" } } } },
  };
  assert.equal(projectSection(p, "project", "ar").description, "current");
  p.translation_source_hash = "new";
  assert.equal(projectSection(p, "project", "ar").description, "old");
  assert.equal(projectSection(p, "project", "en").description, "current");
});
test("pagination merges duplicate IDs without losing newer values", () => {
  assert.deepEqual(
    joinUnique(
      [{ id: "1", name: "old" }],
      [{ id: "1", name: "new" }, { id: "2" }],
    ),
    [{ id: "1", name: "new" }, { id: "2" }],
  );
});
test("filters encode user input and unavailable prices remain unavailable", () => {
  assert.equal(query({ q: "a&b", page: 0, x: "" }), "q=a%26b&page=0");
  assert.equal(money(null, "en"), "Price unavailable");
  assert.equal(money(0, "en"), "Price unavailable");
});
test("write errors are not silently retried and preserve the HTTP failure", async () => {
  let calls = 0;
  const api = makeClient({
    token: async () => "synthetic",
    device: async () => "test",
    fetch: (async () => {
      calls++;
      return new Response(JSON.stringify({ code: "denied" }), { status: 403 });
    }) as typeof fetch,
  });
  await assert.rejects(
    api("/api/leads/one/status", { status: "contacted" }, "PATCH"),
    (e: any) => e instanceof ApiError && e.status === 403,
  );
  assert.equal(calls, 1);
});
test("no session means no network request; server data envelopes supported", async () => {
  let calls = 0;
  const api = makeClient({
    token: async () => undefined,
    device: async () => "test",
    fetch: (async () => {
      calls++;
      return new Response("{}");
    }) as typeof fetch,
  });
  await assert.rejects(api("/api/me"));
  assert.equal(calls, 0);
  const ok = makeClient({
    token: async () => "synthetic",
    device: async () => "test",
    fetch: (async () =>
      new Response(JSON.stringify({ data: { total: 5 } }))) as typeof fetch,
  });
  assert.deepEqual(await ok("/api/leads"), { total: 5 });
});
test("English errors never expose Arabic server diagnostics", () => {
  assert.doesNotMatch(
    friendlyError(new ApiError(403, "", "غير مسموح"), "en"),
    /[\u0600-\u06ff]/,
  );
});
test("an expired server session returns to sign-in even if the gateway is not JSON", async () => {
  let expired = 0;
  const api = makeClient({
    token: async () => "synthetic",
    device: async () => "test",
    expired: () => {
      expired++;
    },
    fetch: (async () =>
      new Response("Unauthorized", { status: 401 })) as typeof fetch,
  });
  await assert.rejects(
    api("/api/me"),
    (e: any) => e instanceof ApiError && e.status === 401,
  );
  assert.equal(expired, 1);
});
