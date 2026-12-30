import React, { useEffect } from "react";
import { AppState, ScrollView, View } from "react-native";
import { useSession } from "./context";
import { useRead } from "./hooks";
import { text, dateText } from "./domain";
import { notificationRoute } from "./notificationRoute";
import { notificationText } from "./notificationText";
import { usePush } from "./push";
import { Button, Card, Label, StateMessage, s } from "./ui";
export function NotificationsInbox({
  back,
  onOpen,
}: {
  back: () => void;
  onOpen?: (id: string) => void;
}) {
  const { employee, language } = useSession();
  const d = useRead("/api/my/notifications?limit=50");
  const push = usePush();
  useEffect(() => { d.reload(); }, [push.revision, d.reload]);
  useEffect(() => {
    const active = AppState.addEventListener("change", (state) => { if (state === "active") d.reload(); });
    const poll = setInterval(() => { if (AppState.currentState === "active") d.reload(); }, 30000);
    return () => { active.remove(); clearInterval(poll); };
  }, [d.reload]);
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
        const copy = notificationText(e, language);
        return (
          <Card key={e.id}>
            <Label style={s.section}>
              {copy.title}
            </Label>
            {!!copy.message && <Label>{copy.message}</Label>}
            <Label style={s.muted}>{dateText(e.created_at, language)}</Label>
            {onOpen && target?.kind === "lead" && (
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
