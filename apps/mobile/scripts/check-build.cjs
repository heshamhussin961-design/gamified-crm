const fs = require("node:fs");
const app = JSON.parse(fs.readFileSync("app.json", "utf8")).expo;
if (process.env.EXPO_PUBLIC_DEMO_MODE === "1") {
  throw new Error(
    "Refusing to build a distributable app with sample data enabled.",
  );
}
if (
  app.ios.bundleIdentifier !== "com.alsaeb.crm" ||
  app.android.package !== "com.alsaeb.crm"
) {
  throw new Error("The Al Saeb application identifiers must be preserved.");
}
console.log("Al Saeb staff build guard passed: live staff sign-in required.");
