import React, { useState } from "react";
import { ActivityIndicator, RefreshControl, ScrollView, View } from "react-native";
import { useSession } from "./context";
import { text, type Row } from "./domain";
import { useRead } from "./hooks";
import { Card, Chip, Label, RowView, StateMessage, colors, s } from "./ui";
import { periods, reportPath, reportValues, type Days } from "./workspace";

export function FinancialSummary({ report }: { report: boolean }) {
  const { language } = useSession();
  const tr = (ar: string, en: string) => text(language, ar, en);
  const [days, setDays] = useState<Days>(30);
  return (
    <View style={{ flex: 1, padding: 16, gap: 12 }}>
      <Label style={s.title}>{report ? tr("التقرير الشامل", "Master report") : tr("لوحة الحسابات", "Accounts")}</Label>
      {report && (
        <RowView style={{ flexWrap: "wrap" }}>
          {periods.map(n => (
            <Chip key={n} active={days === n} onPress={() => setDays(n)}
              label={n + tr(" يوم", " days")} />
          ))}
        </RowView>
      )}
      <SummaryRows key={days} days={report ? days : null} />
    </View>
  );
}

function SummaryRows({ days }: { days: Days | null }) {
  const { language } = useSession();
  const tr = (ar: string, en: string) => text(language, ar, en);
  const { data, loading, error, reload } = useRead<Row>(
    days ? reportPath(days) : "/api/accounts/overview",
  );
  if (loading) return <ActivityIndicator size="large" color={colors.blue} />;
  const master = days && reportValues(data, days);
  const k = data?.kpis;
  const values = days ? master?.slice(2) : [
    k?.deal_volume, k?.revenue, k?.collected, k?.outstanding, k?.expenses, k?.net_profit,
  ];
  if (error || !values || !values.every(Number.isFinite))
    return <StateMessage error={error || new Error("Incomplete summary")} onRetry={reload} />;

  const sales = tr("قيمة الصفقات المعتمدة", "Approved deal value");
  const commission = tr("العمولات المعتمدة", "Approved commissions");
  const labels = days
    ? [tr("الليدز", "Leads"), tr("الصفقات", "Deals"), sales, commission, tr("الإيرادات المحصّلة", "Revenue received")]
    : [sales, commission, tr("المحصّل من العمولة", "Commission collected"), tr("المتبقي من العمولة", "Commission outstanding")];
  labels.push(tr("المصروفات", "Expenses"), tr("صافي الربح", "Net profit"));
  const amount = new Intl.NumberFormat(language === "ar" ? "ar-AE" : "en-AE", {
    style: "currency", currency: "AED", minimumFractionDigits: 2, maximumFractionDigits: 2,
  });
  return (
    <ScrollView refreshControl={<RefreshControl refreshing={loading} onRefresh={reload} />}
      contentContainerStyle={{ gap: 10, paddingBottom: 18 }}>
      {master && <Label style={s.muted}>{tr(
        `من ${master[0]} إلى ${master[1]} بتوقيت دبي`,
        `${master[0]} to ${master[1]} (Dubai time)`,
      )}</Label>}
      {labels.map((label, i) => (
        <Card key={label}>
          <Label style={s.muted}>{label}</Label>
          <Label style={s.section}>{days && i < 2 ? String(values[i]) : amount.format(values[i])}</Label>
        </Card>
      ))}
    </ScrollView>
  );
}
