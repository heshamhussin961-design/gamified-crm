import React from "react";
import { ScrollView, View } from "react-native";
import { useSession } from "./context";
import { useRead } from "./hooks";
import { text, dateText } from "./domain";
import { notificationRoute } from "./notificationRoute";
import { Button, Card, Label, StateMessage, s } from "./ui";
export function NotificationsInbox({
  back,
  onOpen,
}: {
  back: () => void;
  onOpen: (id: string) => void;
}) {
  const { employee, language } = useSession();
  const d = useRead("/api/my/notifications?limit=50");
  const tr = (a: string, e: string) => text(language, a, e);
  return (
    <ScrollView contentContainerStyle={s.body}>
      <Button secondary label={tr("رجوع", "Back")} onPress={back} />
      <Label style={s.title}>{tr("إشعارات الشغل", "Work notifications")}</Label>
      <Button
        secondary
        label={tr("تحديث", "Refresh")}
        busy={d.loading}
        onPress={d.reload}
      />
      {!!d.error && <StateMessage error={d.error} onRetry={d.reload} />}
      {(d.data?.events || []).map((e: any) => {
        const target = notificationRoute(
          e.metadata || {},
          String(employee?.id),
        );
        const labels: Record<string, [string, string]> = {
          lead_assigned: ["ليد جديد", "New lead assigned"],
          lead_batch_assigned: ["دفعة ليدز جديدة", "New lead batch"],
          bot_handoff: ["تحويل عميل من البوت", "Client handoff"],
          lead_followup: ["متابعة عميل", "Client follow-up"],
        };
        return (
          <Card key={e.id}>
            <Label style={s.section}>
              {language === "ar"
                ? e.title
                : labels[e.event_type]?.[1] || "Work update"}
            </Label>
            {language === "ar" && !!e.message && <Label>{e.message}</Label>}
            <Label style={s.muted}>{dateText(e.created_at, language)}</Label>
            {target?.kind === "lead" && (
              <Button
                label={tr("فتح العميل", "Open lead")}
                onPress={() => onOpen(target.id!)}
              />
            )}
          </Card>
        );
      })}
      {!d.loading && !d.error && !d.data?.events?.length && (
        <StateMessage
          empty={tr("لا توجد إشعارات حتى الآن", "No notifications yet")}
        />
      )}
      <View style={{ height: 20 }} />
    </ScrollView>
  );
}
