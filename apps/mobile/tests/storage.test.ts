import { test } from "node:test";
import assert from "node:assert/strict";
import { chunkedStorage } from "../src/secureStorage";
test("large Unicode sessions stay inside keychain item limits and are removed on sign out", async () => {
  const data = new Map<string, string>();
  const store = chunkedStorage({
    getItem: async (k) => data.get(k) || null,
    setItem: async (k, v) => {
      assert.ok(Buffer.byteLength(v) < 2048);
      data.set(k, v);
    },
    removeItem: async (k) => {
      data.delete(k);
    },
  });
  const session = "اسم الموظف 项目员工 🏡".repeat(1000);
  await store.setItem("session", session);
  assert.equal(await store.getItem("session"), session);
  await store.removeItem("session");
  assert.equal(data.size, 0);
});
test("a failed partial save preserves the last valid session", async () => {
  const data = new Map<string, string>();
  let fail = false;
  const store = chunkedStorage({
    getItem: async (k) => data.get(k) || null,
    setItem: async (k, v) => {
      if (fail && k.endsWith(".1")) throw new Error("secure write failed");
      data.set(k, v);
    },
    removeItem: async (k) => {
      data.delete(k);
    },
  });
  await store.setItem("session", "old");
  fail = true;
  await assert.rejects(store.setItem("session", "x".repeat(2000)));
  assert.equal(await store.getItem("session"), "old");
  assert.equal(data.size, 2);
});
