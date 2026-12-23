import React, { useEffect, useState } from "react";
import {
  ActivityIndicator,
  BackHandler,
  Image,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  View,
} from "react-native";
import { SafeAreaProvider, SafeAreaView } from "react-native-safe-area-context";
import { StatusBar } from "expo-status-bar";
import { SessionProvider, useSession } from "./context";
import { PushProvider, usePush } from "./push";
import { canOpen, homeTab } from "./workspace";
import { FinancialSummary } from "./FinancialSummary";
import { NotificationsInbox } from "./notificationsScreen";
import { DEMO, text } from "./domain";
import {
  Button,
  Card,
  Field,
  Icon,
  Label,
  RowView,
  StateMessage,
  colors,
  s,
} from "./ui";
import {
  AddLead,
  LeadDetail,
  Leads,
  Profile,
  ProjectDetail,
  Projects,
} from "./screens";
function Login() {
  const {
    language,
    setLanguage,
    login,
    verify,
    factor,
    error: sessionError,
    retry,
    logout,
  } = useSession();
  const tr = (a: string, e: string) => text(language, a, e);
  const [email, setEmail] = useState(""),
    [password, setPassword] = useState(""),
    [code, setCode] = useState(""),
    [busy, setBusy] = useState(false),
    [error, setError] = useState<unknown>();
  const submit = async () => {
    if (busy) return;
    setBusy(true);
    setError(undefined);
    try {
      if (factor) await verify(code);
      else await login(email, password);
      setPassword("");
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };
  return (
    <KeyboardAvoidingView
      behavior={Platform.OS === "ios" ? "padding" : undefined}
      style={s.screen}
    >
      <ScrollView
        keyboardShouldPersistTaps="handled"
        contentContainerStyle={{
          flexGrow: 1,
          justifyContent: "center",
          padding: 26,
          gap: 24,
          maxWidth: 520,
          width: "100%",
          alignSelf: "center",
        }}
      >
        <RowView style={{ justifyContent: "space-between" }}>
          <Image
            source={require("../assets/icon.png")}
            style={{ width: 68, height: 68, borderRadius: 18 }}
          />
          <Button
            secondary
            label={language === "ar" ? "English" : "Arabic"}
            onPress={() => setLanguage(language === "ar" ? "en" : "ar")}
          />
        </RowView>
        <View style={{ gap: 8 }}>
          <Label
            style={{
              fontSize: 12,
              letterSpacing: 3,
              color: colors.gold,
              fontWeight: "700",
            }}
          >
            AL SAEB · REAL ESTATE
          </Label>
          <Label style={s.title}>
            {factor
              ? tr("تأكيد هويتك", "Verify it’s you")
              : tr("شغلك أقرب إليك", "Your work. Within reach.")}
          </Label>
          <Label style={{ color: colors.muted }}>
            {factor
              ? tr(
                  "اكتب رمز التحقق من تطبيق المصادقة",
                  "Enter the code from your authenticator app",
                )
              : tr(
                  "ليدزك ومشاريعك وخطوتك الجاية، في مكان واحد",
                  "Your leads, projects and next move, all in one place.",
                )}
          </Label>
        </View>
        <Card>
          {factor ? (
            <Field
              label={tr("رمز التحقق", "Verification code")}
              value={code}
              onChangeText={setCode}
              keyboardType="number-pad"
              maxLength={6}
              autoComplete="one-time-code"
            />
          ) : (
            <>
              <Field
                label={tr("البريد الإلكتروني", "Email address")}
                value={email}
                onChangeText={setEmail}
                keyboardType="email-address"
                autoCapitalize="none"
                autoComplete="email"
              />
              <Field
                label={tr("كلمة المرور", "Password")}
                value={password}
                onChangeText={setPassword}
                secureTextEntry
                autoComplete="current-password"
                onSubmitEditing={() => void submit()}
              />
            </>
          )}
          <Button
            label={
              factor ? tr("تأكيد", "Verify") : tr("تسجيل الدخول", "Sign in")
            }
            disabled={factor ? code.length !== 6 : !email.trim() || !password}
            busy={busy}
            onPress={() => void submit()}
          />
          {factor && (
            <Button
              secondary
              disabled={busy}
              label={tr("الدخول بحساب آخر", "Use another account")}
              onPress={() => void logout().catch(setError)}
            />
          )}
        </Card>
        {!!(error || sessionError) && (
          <StateMessage
            error={error || sessionError}
            onRetry={() => void retry()}
          />
        )}
        <Label style={{ ...s.muted, textAlign: "center" }}>
          {tr(
            "استخدم حساب الموظف الحالي في الصائب",
            "Use your existing Al Saeb staff account",
          )}
        </Label>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}
function Workspace() {
  const { employee, language, loading } = useSession();
  const push = usePush();
  const role = employee?.role ?? "";
  const home = homeTab(role);
  const [selection, setTab] = useState<string>(home),
    [target, setDetail] = useState<{ kind: string; id?: string } | null>(null),
    [refresh, setRefresh] = useState(0);
  const tab = canOpen(role, selection) ? selection : home;
  const detail = target && canOpen(role, target.kind) ? target : null;
  useEffect(() => {
    const sub = BackHandler.addEventListener("hardwareBackPress", () => {
      if (detail) {
        setDetail(null);
        if (detail.kind === "lead") setRefresh((x) => x + 1);
        return true;
      }
      if (tab !== home) {
        setTab(home);
        return true;
      }
      return false;
    });
    return () => sub.remove();
  }, [detail, tab, home]);
  useEffect(() => {
    setDetail(null);
    setTab(home);
  }, [employee?.id, role, home]);
  useEffect(() => {
    if (employee && push.route && canOpen(role, push.route.kind)) {
      setDetail({ kind: push.route.kind, id: push.route.id });
      setRefresh((x) => x + 1);
    }
  }, [push.route?.nonce, role]);
  if (loading)
    return (
      <View style={[s.screen, { justifyContent: "center" }]}>
        <ActivityIndicator size="large" color={colors.blue} />
      </View>
    );
  if (!employee) return <Login />;
  const tr = (a: string, e: string) => text(language, a, e);
  const back = () => {
    setDetail(null);
    if (detail?.kind === "lead") setRefresh((x) => x + 1);
  };
  return (
    <View
      style={{ flex: 1, width: "100%", maxWidth: 900, alignSelf: "center" }}
    >
      {DEMO && (
        <View style={{ backgroundColor: "#FFF2CC", padding: 7 }}>
          <Label
            style={{ fontSize: 12, textAlign: "center", color: "#72551C" }}
          >
            {tr(
              "معاينة ببيانات تجريبية — الحفظ هنا لا يغيّر الـCRM",
              "Preview with sample data — changes here do not affect the CRM",
            )}
          </Label>
        </View>
      )}
      {!detail && (
        <View
          key="workspace-header"
          style={{
            paddingHorizontal: 20,
            paddingVertical: 12,
            backgroundColor: colors.white,
          }}
        >
          <RowView style={{ justifyContent: "space-between" }}>
            <RowView>
              <Image
                source={require("../assets/icon.png")}
                style={{ width: 34, height: 34, borderRadius: 9 }}
              />
              <Label style={{ fontSize: 14, fontWeight: "800" }}>AL SAEB</Label>
            </RowView>
            <RowView>
              {canOpen(role, "notifications") && <Pressable
                accessibilityRole="button"
                accessibilityLabel={tr("الإشعارات", "Notifications")}
                onPress={() => setDetail({ kind: "notifications" })}
                style={{ padding: 10 }}
              >
                <Icon
                  name="notifications-outline"
                  color={colors.blue}
                  size={25}
                />
              </Pressable>}
              <Pressable
                accessibilityRole="button"
                accessibilityLabel={tr("فتح حسابي", "Open my profile")}
                onPress={() => setTab("profile")}
                style={{ minHeight: 44, justifyContent: "center" }}
              >
                <RowView>
                  <Label style={{ fontSize: 13, color: colors.muted }}>
                    {employee.full_name?.split(" ")[0]}
                  </Label>
                  <Icon
                    name="person-circle-outline"
                    color={colors.blue}
                    size={28}
                  />
                </RowView>
              </Pressable>
            </RowView>
          </RowView>
        </View>
      )}
      <View
        key={"workspace-list-" + employee.id + "-" + role}
        style={{ flex: 1, display: detail ? "none" : "flex" }}
      >
        {tab === "leads" ? (
          <Leads
            refresh={refresh}
            onOpen={(id) => setDetail({ kind: "lead", id })}
            onAdd={() => setDetail({ kind: "add" })}
          />
        ) : tab === "projects" ? (
          <Projects onOpen={(id) => setDetail({ kind: "project", id })} />
        ) : tab === "reports" || tab === "accounts" ? (
          <FinancialSummary key={tab} report={tab === "reports"} />
        ) : (
          <Profile />
        )}
      </View>
      {detail && (
        <View key="workspace-detail" style={{ flex: 1 }}>
          {detail?.kind === "lead" ? (
            <LeadDetail id={detail.id!} back={back} />
          ) : detail?.kind === "project" ? (
            <ProjectDetail id={detail.id!} back={back} />
          ) : detail?.kind === "add" ? (
            <AddLead
              back={back}
              onCreated={() => {
                back();
                setRefresh((x) => x + 1);
              }}
            />
          ) : detail?.kind === "notifications" ? (
            <NotificationsInbox
              back={back}
              onOpen={canOpen(role, "lead") ? (id) => setDetail({ kind: "lead", id }) : undefined}
            />
          ) : null}
        </View>
      )}
      {!detail && (
        <View
          style={[
            s.bottom,
            { flexDirection: language === "ar" ? "row-reverse" : "row" },
          ]}
        >
          {[
            ["leads", tr("الليدز", "Leads"), "people-outline"],
            ["projects", tr("المشاريع", "Projects"), "business-outline"],
            ["reports", tr("التقارير", "Reports"), "bar-chart-outline"],
            ["accounts", tr("الحسابات", "Accounts"), "wallet-outline"],
            ["profile", tr("حسابي", "Profile"), "person-outline"],
          ].filter(([key]) => canOpen(role, key)).map(([key, label, icon]) => (
            <Pressable
              key={key}
              accessibilityRole="tab"
              accessibilityLabel={label}
              accessibilityState={{ selected: tab === key }}
              onPress={() => setTab(key)}
              style={[s.nav, tab === key && { backgroundColor: "#EDF3FE" }]}
            >
              <Icon
                name={icon as any}
                color={tab === key ? colors.blue : colors.muted}
              />
              <Label
                style={{
                  fontSize: 11,
                  lineHeight: 17,
                  fontWeight: "700",
                  color: tab === key ? colors.blue : colors.muted,
                }}
              >
                {label}
              </Label>
            </Pressable>
          ))}
        </View>
      )}
    </View>
  );
}
export default function App() {
  return (
    <SafeAreaProvider>
      <SessionProvider>
        <SafeAreaView style={s.screen} edges={["top", "bottom"]}>
          <StatusBar style="dark" />
          <PushProvider>
            <Workspace />
          </PushProvider>
        </SafeAreaView>
      </SessionProvider>
    </SafeAreaProvider>
  );
}
