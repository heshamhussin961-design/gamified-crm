import { test } from "node:test";
import assert from "node:assert/strict";
import { notificationRoute } from "../src/notificationRoute";
import { displayProjectValue, projectFieldLabel } from "../src/projectDetails";
import { notificationText } from "../src/notificationText";
test("English inbox shows translated staff details without Arabic system prose", () => {
  const event = { title: "دخول للنظام", message: "Sam فتح النظام دلوقتي", title_en: "Signed in", message_en: "Sam just opened the system" };
  assert.deepEqual(notificationText(event, "en"), { title: "Signed in", message: "Sam just opened the system" });
  assert.equal(notificationText(event, "ar").message, event.message);
  assert.deepEqual(notificationText({ title: "نص قديم", message: "رسالة" }, "en"), { title: "Work update", message: "" });
});
const id = "dc00483f-dfd8-4644-b3d4-0fa73d00c280";
test("notification deep links stay within the signed-in account and known CRM screens", () => {
  assert.deepEqual(
    notificationRoute({ url: "/admin#lead-" + id, employee_id: "me" }, "me"),
    { kind: "lead", id },
  );
  assert.equal(
    notificationRoute({ url: "/admin#lead-" + id, employee_id: "other" }, "me"),
    undefined,
  );
  assert.equal(
    notificationRoute({ url: "https://evil.invalid/admin#lead-" + id }, "me"),
    undefined,
  );
  assert.equal(
    notificationRoute({ url: "javascript:alert(1)" }, "me"),
    undefined,
  );
  assert.equal(
    notificationRoute({ url: "/admin#lead-../../secret" }, "me")?.kind,
    "notifications",
  );
  assert.deepEqual(notificationRoute({ lead_id: id }, "me"), {
    kind: "lead",
    id,
  });
});
test("real catalogue shapes hide technical media fields and preserve project facts including zero", () => {
  const raw = {
    id: 3978,
    overview: "## Office building",
    cover_image: {
      url: "https://example.com/photo",
      metadata: { width: 1500 },
    },
    amenities: [
      {
        id: 1,
        icon: null,
        amenity: {
          name: "Outdoor Gym",
          icon: { metadata: { mime: "image/webp", width: 793 } },
        },
      },
    ],
    readiness_progress: 0,
    has_post_handover: false,
    broker: null,
  };
  assert.deepEqual(displayProjectValue(raw), {
    overview: "Office building",
    amenities: [{ name: "Outdoor Gym" }],
    readiness_progress: 0,
    has_post_handover: false,
  });
  assert.equal(
    displayProjectValue({ metadata: { width: 1 }, empty: [] }),
    undefined,
  );
  assert.equal(projectFieldLabel("floor_label", "ar"), "الطابق");
  assert.equal(projectFieldLabel("unknown", "ar"), "تفاصيل إضافية");
  assert.equal(
    projectFieldLabel("registry", "en", { registry: "السجل" }),
    "registry",
  );
});
