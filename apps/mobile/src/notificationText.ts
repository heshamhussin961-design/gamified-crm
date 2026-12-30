export function notificationText(event: Record<string, any>, language: string) {
  if (language === "ar") return { title: event.title || "تحديث شغل", message: event.message || "" };
  return { title: event.title_en || "Work update", message: event.message_en || "" };
}
