import React, { useState, useEffect } from "react";
import {
  View,
  ScrollView,
  FlatList,
  Pressable,
  ActivityIndicator,
  Modal,
  Linking,
  Image,
  Platform,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import * as ImagePicker from "expo-image-picker";
import { api, useSession } from "./context";
import { useRead, usePaged, useDebounce } from "./hooks";
import {
  DEMO,
  Row,
  text,
  nameOf,
  statusOf,
  statuses,
  regions,
  money,
  dateText,
  query,
  phoneLink,
  safeLink,
  projectSection,
  friendlyError,
  ORIGIN,
} from "./domain";
import {
  Button,
  Card,
  Chip,
  Field,
  Icon,
  Label,
  ProjectImage,
  RowView,
  StateMessage,
  colors,
  s,
} from "./ui";
import { displayProjectValue, projectFieldLabel } from "./projectDetails";
import { usePush } from "./push";
const GAP = <View style={{ height: 14 }} />;
function Busy() {
  return <ActivityIndicator style={{ padding: 30 }} color={colors.blue} />;
}
export function Options({
  visible,
  title,
  options,
  onPick,
  onClose,
  error,
  loading,
  onRetry,
}: {
  visible: boolean;
  title: string;
  options: { value: string; label: string }[];
  onPick: (v: string) => void;
  onClose: () => void;
  error?: unknown;
  loading?: boolean;
  onRetry?: () => void;
}) {
  const { language } = useSession();
  const [search, setSearch] = useState("");
  useEffect(() => setSearch(""), [visible]);
  return (
    <Modal
      visible={visible}
      animationType="slide"
      presentationStyle="pageSheet"
      onRequestClose={onClose}
    >
      <SafeAreaView style={s.screen}>
        <View style={s.body}>
          <RowView style={{ justifyContent: "space-between" }}>
            <Label style={s.section}>{title}</Label>
            <Button
              secondary
              label={text(language, "إغلاق", "Close")}
              onPress={onClose}
            />
          </RowView>
          <Field
            placeholder={text(language, "بحث…", "Search…")}
            value={search}
            onChangeText={setSearch}
          />
        </View>
        {loading ? (
          <Busy />
        ) : error ? (
          <StateMessage error={error} onRetry={onRetry} />
        ) : null}
        <FlatList
          data={options.filter((o) =>
            o.label.toLowerCase().includes(search.toLowerCase()),
          )}
          keyExtractor={(o) => o.value}
          keyboardShouldPersistTaps="handled"
          contentContainerStyle={{ padding: 20 }}
          renderItem={({ item }) => (
            <Pressable
              accessibilityRole="button"
              onPress={() => {
                onPick(item.value);
                onClose();
              }}
              style={{
                padding: 16,
                borderBottomWidth: 1,
                borderColor: colors.line,
              }}
            >
              <Label>{item.label}</Label>
            </Pressable>
          )}
        />
      </SafeAreaView>
    </Modal>
  );
}
export function Header({
  title,
  subtitle,
  back,
  extra,
}: {
  title: string;
  subtitle?: string;
  back?: () => void;
  extra?: React.ReactNode;
}) {
  const { language } = useSession();
  return (
    <View style={{ padding: 20, paddingBottom: 16, gap: 5 }}>
      <RowView style={{ justifyContent: "space-between" }}>
        <View style={{ flex: 1 }}>
          {subtitle && <Label style={s.muted}>{subtitle}</Label>}
          <Label style={s.title}>{title}</Label>
        </View>
        {back ? (
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={text(language, "رجوع", "Back")}
            onPress={back}
            style={{ padding: 12 }}
          >
            <Icon name={language === "ar" ? "arrow-forward" : "arrow-back"} />
          </Pressable>
        ) : (
          extra
        )}
      </RowView>
    </View>
  );
}
export function Leads({
  onOpen,
  onAdd,
  refresh = 0,
}: {
  onOpen: (id: string) => void;
  onAdd: () => void;
  refresh?: number;
}) {
  const { language, employee } = useSession();
  const tr = (a: string, e: string) => text(language, a, e);
  const [search, setSearch] = useState(""),
    [group, setGroup] = useState("batch"),
    [status, setStatus] = useState("");
  const d = usePaged(
    "/api/leads?" + query({ search: useDebounce(search), group, status }),
    "leads",
  );
  const batches = useRead("/api/lead-batches");
  useEffect(() => {
    if (refresh) {
      d.reload();
      batches.reload();
    }
  }, [refresh]);
  const b = batches.data?.batches?.find(
    (v: Row) => v.employee_id === employee?.id,
  );
  return (
    <View style={s.screen}>
      <FlatList
        data={d.rows}
        keyExtractor={(r) => r.id}
        contentContainerStyle={s.body}
        refreshing={d.loading && d.rows.length === 0}
        onRefresh={() => {
          d.reload();
          batches.reload();
        }}
        onEndReached={() => {
          if (!d.error) d.loadMore();
        }}
        onEndReachedThreshold={0.4}
        ItemSeparatorComponent={() => GAP}
        ListHeaderComponent={
          <View style={{ gap: 16, paddingBottom: 18 }}>
            <RowView style={{ justifyContent: "space-between" }}>
              <View>
                <Label style={s.muted}>
                  {tr(
                    "كل فرصة تبدأ بمحادثة",
                    "Every opportunity starts with a conversation",
                  )}
                </Label>
                <Label style={s.title}>{tr("الليدز", "Your leads")}</Label>
              </View>
              <Pressable
                accessibilityRole="button"
                accessibilityLabel={tr("إضافة ليد", "Add lead")}
                onPress={onAdd}
                style={{
                  padding: 12,
                  backgroundColor: colors.blue,
                  borderRadius: 14,
                }}
              >
                <Icon name="add" color="#fff" />
              </Pressable>
            </RowView>
            {b && (
              <Card
                style={{
                  backgroundColor: colors.navy,
                  borderColor: colors.navy,
                }}
              >
                <RowView style={{ justifyContent: "space-between" }}>
                  <View>
                    <Label style={{ color: "#C5D7E9", fontSize: 13 }}>
                      {tr("دفعتك الحالية", "Your current batch")}
                    </Label>
                    <Label
                      style={{ color: "#fff", fontSize: 21, fontWeight: "800" }}
                    >
                      {tr("نتائج التواصل", "Contact outcomes")}
                    </Label>
                  </View>
                  <Label
                    style={{
                      color: "#fff",
                      fontSize: 24,
                      fontWeight: "800",
                      writingDirection: "ltr",
                    }}
                  >
                    {b.recorded} / 50
                  </Label>
                </RowView>
                <View
                  style={{
                    height: 6,
                    backgroundColor: "#38516B",
                    borderRadius: 4,
                    overflow: "hidden",
                  }}
                >
                  <View
                    style={{
                      height: 6,
                      width: `${Math.min(100, Number(b.recorded) * 2)}%`,
                      backgroundColor: "#D4B572",
                    }}
                  />
                </View>
                <Label style={{ fontSize: 12, color: "#C5D7E9" }}>
                  {tr(
                    "سجّل نتيجة كل ليد عشان تفتح الدفعة التالية",
                    "Record every outcome to unlock your next batch",
                  )}
                </Label>
              </Card>
            )}
            {!!batches.error && (
              <StateMessage error={batches.error} onRetry={batches.reload} />
            )}
            {batches.data?.enabled && !batches.data.runtime?.healthy && (
              <Label style={{ color: "#956721", fontSize: 12 }}>
                {tr(
                  "تحديث الدفعات متأخر؛ النتائج محفوظة",
                  "Batch refresh is delayed; your outcomes are saved",
                )}
              </Label>
            )}
            <Field
              placeholder={tr("ابحث بالاسم أو الرقم", "Search name or number")}
              value={search}
              onChangeText={setSearch}
            />
            <ScrollView
              horizontal
              showsHorizontalScrollIndicator={false}
              contentContainerStyle={{
                gap: 8,
                flexDirection: language === "ar" ? "row-reverse" : "row",
              }}
            >
              {[
                ["batch", tr("الدفعة الحالية", "Current batch")],
                ["batch_followups", tr("متابعات سابقة", "Earlier follow-ups")],
                ["", tr("كل الليدز", "All leads")],
              ].map(([v, l]) => (
                <Chip
                  key={v}
                  label={l}
                  active={group === v}
                  onPress={() => setGroup(v)}
                />
              ))}
            </ScrollView>
            <ScrollView
              horizontal
              showsHorizontalScrollIndicator={false}
              contentContainerStyle={{ gap: 8 }}
            >
              {["", "new", "interested", "no_answer", "meeting_set"].map(
                (v) => (
                  <Chip
                    key={v}
                    label={
                      v ? statusOf(v, language) : tr("كل الحالات", "Any status")
                    }
                    active={status === v}
                    onPress={() => setStatus(v)}
                  />
                ),
              )}
            </ScrollView>
            <Label style={s.muted}>
              {tr("نتائج مطابقة", "Matching leads")} ·{" "}
              {d.total.toLocaleString()}
            </Label>
          </View>
        }
        renderItem={({ item }) => (
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={
              tr("فتح ليد ", "Open lead ") +
              (item.name || item.phone || tr("بدون اسم", "Unnamed lead"))
            }
            onPress={() => onOpen(item.id)}
          >
            <Card>
              <RowView>
                <View
                  style={{
                    width: 45,
                    height: 45,
                    borderRadius: 15,
                    backgroundColor: "#EDF3FE",
                    alignItems: "center",
                    justifyContent: "center",
                  }}
                >
                  <Label style={{ color: colors.blue, fontWeight: "700" }}>
                    {String(item.name || "?").slice(0, 2)}
                  </Label>
                </View>
                <View style={{ flex: 1 }}>
                  <Label style={{ fontWeight: "700", fontSize: 17 }}>
                    {item.name || item.phone || tr("بدون اسم", "Unnamed lead")}
                  </Label>
                  <Label style={s.muted}>
                    {item.preferred_location || "—"}
                  </Label>
                </View>
                <Icon
                  name={language === "ar" ? "chevron-back" : "chevron-forward"}
                  size={18}
                  color={colors.muted}
                />
              </RowView>
              <RowView style={{ justifyContent: "space-between" }}>
                <View
                  style={{
                    backgroundColor:
                      item.status === "interested" ? "#E5F4EB" : "#EDF3FE",
                    paddingVertical: 4,
                    paddingHorizontal: 10,
                    borderRadius: 7,
                  }}
                >
                  <Label
                    style={{
                      fontSize: 12,
                      color:
                        item.status === "interested"
                          ? colors.green
                          : colors.blue,
                    }}
                  >
                    {statusOf(item.status, language)}
                  </Label>
                </View>
                <Label style={{ fontSize: 13, fontWeight: "600" }}>
                  {money(item.budget, language)}
                </Label>
              </RowView>
              <Label style={{ fontSize: 12, color: colors.muted }}>
                {dateText(item.created_at, language)}
              </Label>
            </Card>
          </Pressable>
        )}
        ListEmptyComponent={
          d.loading ? (
            <Busy />
          ) : !d.error ? (
            <StateMessage
              empty={tr(
                "مفيش ليدز مطابقة للفلاتر الحالية",
                "No leads match these filters",
              )}
            />
          ) : undefined
        }
        ListFooterComponent={
          d.error ? (
            <StateMessage error={d.error} onRetry={d.reload} />
          ) : d.loading && d.rows.length > 0 ? (
            <Busy />
          ) : undefined
        }
      />
    </View>
  );
}
export function LeadDetail({ id, back }: { id: string; back: () => void }) {
  const { language, employee } = useSession();
  const tr = (a: string, e: string) => text(language, a, e);
  const d = useRead("/api/leads/" + encodeURIComponent(id));
  const lead = d.data?.lead;
  const [picker, setPicker] = useState(false),
    [note, setNote] = useState(""),
    [busy, setBusy] = useState(false),
    [error, setError] = useState<unknown>(),
    [saved, setSaved] = useState(false);
  const save = async (body: Row, suffix: string, method: string) => {
    if (busy) return;
    setBusy(true);
    setError(undefined);
    setSaved(false);
    try {
      await api("/api/leads/" + encodeURIComponent(id) + suffix, body, method);
      setNote("");
      setSaved(true);
      d.reload();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };
  const call = phoneLink(lead?.phone);
  return (
    <View style={s.screen}>
      <Header title={tr("تفاصيل الليد", "Lead details")} back={back} />
      {d.loading ? (
        <Busy />
      ) : d.error ? (
        <StateMessage error={d.error} onRetry={d.reload} />
      ) : (
        lead && (
          <ScrollView
            contentContainerStyle={s.body}
            keyboardShouldPersistTaps="handled"
          >
            <Card>
              <Label style={{ fontSize: 25, fontWeight: "800" }}>
                {lead.name || lead.phone || tr("بدون اسم", "Unnamed lead")}
              </Label>
              <Label style={s.muted}>{lead.preferred_location || "—"}</Label>
              <RowView style={{ justifyContent: "space-between" }}>
                <Label>{statusOf(lead.status, language)}</Label>
                <Label style={{ fontWeight: "700" }}>
                  {money(lead.budget, language)}
                </Label>
              </RowView>
              <Label style={{ writingDirection: "ltr" }}>
                {lead.phone ||
                  tr(
                    "رقم التواصل غير ظاهر لحسابك",
                    "Contact number is not visible to your account",
                  )}
              </Label>
              {call && (
                <Button
                  label={tr("اتصال بالعميل", "Call client")}
                  icon="call-outline"
                  onPress={() => void Linking.openURL(call).catch(setError)}
                />
              )}
              <Button
                secondary
                disabled={busy}
                label={tr("تسجيل نتيجة التواصل", "Record contact outcome")}
                onPress={() => setPicker(true)}
              />
            </Card>
            <Card>
              <Label style={s.section}>
                {tr("موعد المتابعة", "Follow-up deadline")}
              </Label>
              <Label>{dateText(lead.followup_deadline, language)}</Label>
              <Label style={s.muted}>
                {tr(
                  "المهتمون والمتابعات يفضلوا محفوظين مع صاحب الليد",
                  "Interested leads and follow-ups stay with their owner",
                )}
              </Label>
            </Card>
            {saved && (
              <Label style={{ color: colors.green }}>
                {DEMO
                  ? tr("اتحفظ في المعاينة", "Saved in the preview")
                  : tr("اتحفظ في الـCRM", "Saved to the CRM")}
              </Label>
            )}
            {!!error && (
              <StateMessage
                error={error}
                onRetry={() => {
                  setError(undefined);
                  d.reload();
                }}
              />
            )}
            <Card>
              <Label style={s.section}>{tr("ملاحظة جديدة", "New note")}</Label>
              <Field
                multiline
                value={note}
                onChangeText={setNote}
                maxLength={4000}
                placeholder={tr(
                  "اكتب ملخص المكالمة أو الخطوة الجاية…",
                  "Write the call summary or next step…",
                )}
                style={{ minHeight: 115, textAlignVertical: "top" }}
              />
              <Button
                label={tr("حفظ الملاحظة", "Save note")}
                busy={busy}
                disabled={!note.trim()}
                onPress={() =>
                  void save({ note_text: note.trim() }, "/notes", "POST")
                }
              />
            </Card>
            <Label style={s.section}>
              {tr("سجل الملاحظات", "Notes history")}
            </Label>
            {(d.data.notes || []).map((n: Row) => (
              <Card key={n.id}>
                <Label>{n.note_text || n.text || "—"}</Label>
                <Label style={s.muted}>
                  {dateText(n.created_at, language)}
                </Label>
              </Card>
            ))}
            {!d.data.notes?.length && (
              <Label style={s.muted}>
                {tr("لسه مفيش ملاحظات", "No notes yet")}
              </Label>
            )}
          </ScrollView>
        )
      )}
      <Options
        visible={picker}
        title={tr("نتيجة التواصل", "Contact outcome")}
        options={Object.keys(statuses)
          .filter(
            (k) =>
              k !== "new" &&
              (employee?.role !== "telesales" || k !== "closed_won"),
          )
          .map((value) => ({ value, label: statusOf(value, language) }))}
        onClose={() => setPicker(false)}
        onPick={(status) => void save({ status }, "/status", "PATCH")}
      />
    </View>
  );
}
export function AddLead({
  back,
  onCreated,
}: {
  back: () => void;
  onCreated: () => void;
}) {
  const { language } = useSession();
  const tr = (a: string, e: string) => text(language, a, e);
  const [name, setName] = useState(""),
    [phone, setPhone] = useState(""),
    [busy, setBusy] = useState(false),
    [error, setError] = useState<unknown>();
  return (
    <View style={s.screen}>
      <Header title={tr("إضافة ليد", "Add a lead")} back={back} />
      <ScrollView contentContainerStyle={s.body}>
        <Card>
          <Field
            label={tr("اسم العميل", "Client name")}
            value={name}
            onChangeText={setName}
            maxLength={100}
          />
          <Field
            label={tr("رقم الهاتف مع كود الدولة", "Phone with country code")}
            value={phone}
            onChangeText={setPhone}
            keyboardType="phone-pad"
            maxLength={22}
          />
          <Button
            label={tr("حفظ الليد", "Save lead")}
            busy={busy}
            disabled={!name.trim() || !phoneLink(phone)}
            onPress={() => {
              setBusy(true);
              setError(undefined);
              void api("/api/leads", {
                name: name.trim(),
                phone: phone.replace(/[^\d+]/g, ""),
                source: "manual",
              })
                .then(onCreated)
                .catch(setError)
                .finally(() => setBusy(false));
            }}
          />
        </Card>
        {!!error && <StateMessage error={error} />}
      </ScrollView>
    </View>
  );
}
export function Projects({ onOpen }: { onOpen: (id: string) => void }) {
  const { language } = useSession();
  const tr = (a: string, e: string) => text(language, a, e);
  const [search, setSearch] = useState(""),
    [region, setRegion] = useState(""),
    [developer, setDeveloper] = useState(""),
    [sale, setSale] = useState(""),
    [filter, setFilter] = useState("");
  const dev = useRead("/api/offplan/catalog/developers");
  const d = usePaged(
    "/api/offplan/catalog?" +
      query({
        q: useDebounce(search),
        region,
        developer_id: developer,
        sale_status: sale,
        date_field: "construction_start",
        sort_order: "desc",
      }),
    "projects",
    true,
  );
  const devName = dev.data?.developers?.find((x: Row) => x.id === developer);
  const label =
    filter === "region"
      ? tr("الإمارة", "Emirate")
      : filter === "sale"
        ? tr("حالة البيع", "Sales status")
        : tr("المطور", "Developer");
  const options =
    filter === "region"
      ? regions.map(([value, ar]) => ({
          value,
          label: language === "ar" ? ar : value,
        }))
      : filter === "sale"
        ? [
            { value: "on_sale", label: tr("متاح للبيع", "On sale") },
            {
              value: "eoi",
              label: tr("تسجيل اهتمام", "Expression of interest"),
            },
            { value: "sold_out", label: tr("مباع بالكامل", "Sold out") },
          ]
        : (dev.data?.developers || []).map((p: Row) => ({
            value: p.id,
            label: nameOf(p, "name", language),
          }));
  return (
    <View style={s.screen}>
      <FlatList
        data={d.rows}
        keyExtractor={(r) => r.id}
        contentContainerStyle={s.body}
        refreshing={d.loading && !d.rows.length}
        onRefresh={d.reload}
        onEndReached={() => {
          if (!d.error) d.loadMore();
        }}
        onEndReachedThreshold={0.4}
        ItemSeparatorComponent={() => GAP}
        ListHeaderComponent={
          <View style={{ gap: 16, paddingBottom: 18 }}>
            <Label style={s.muted}>
              {tr(
                "فرص عقارية في كل الإمارات",
                "Opportunities across the Emirates",
              )}
            </Label>
            <Label style={s.title}>
              {tr("اكتشف المشاريع", "Discover projects")}
            </Label>
            <Field
              placeholder={tr(
                "اسم المشروع أو المنطقة…",
                "Project or neighbourhood…",
              )}
              value={search}
              onChangeText={setSearch}
            />
            <ScrollView
              horizontal
              showsHorizontalScrollIndicator={false}
              contentContainerStyle={{ gap: 8 }}
            >
              <Chip
                label={
                  region
                    ? regions.find((r) => r[0] === region)?.[
                        language === "ar" ? 1 : 0
                      ] || region
                    : tr("كل الإمارات", "All Emirates")
                }
                active={!!region}
                onPress={() => setFilter("region")}
              />
              <Chip
                label={
                  devName
                    ? nameOf(devName, "name", language)
                    : tr("المطور", "Developer")
                }
                active={!!developer}
                onPress={() => setFilter("developer")}
              />
              <Chip
                label={tr("حالة البيع", "Sales status")}
                active={!!sale}
                onPress={() => setFilter("sale")}
              />
            </ScrollView>
            <RowView style={{ justifyContent: "space-between" }}>
              <Label style={s.muted}>
                {d.total.toLocaleString()}{" "}
                {tr("مشروع مطابق", "matching projects")}
              </Label>
              <Label style={{ ...s.muted, color: colors.blue }}>
                {tr("الأحدث بناءً أولًا", "Newest construction first")}
              </Label>
            </RowView>
          </View>
        }
        renderItem={({ item }) => (
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={
              tr("فتح مشروع ", "Open project ") + nameOf(item, "name", language)
            }
            onPress={() => onOpen(item.id)}
            style={{
              borderRadius: 20,
              overflow: "hidden",
              backgroundColor: colors.white,
              borderWidth: 1,
              borderColor: colors.line,
            }}
          >
            <ProjectImage uri={safeLink(item.images?.[0])} />
            <View style={{ padding: 18, gap: 8 }}>
              <Label style={{ fontSize: 19, fontWeight: "800" }}>
                {nameOf(item, "name", language)}
              </Label>
              <Label style={s.muted}>
                {nameOf(item, "developer", language)}
              </Label>
              <RowView>
                <Icon name="location-outline" size={16} color={colors.muted} />
                <Label style={s.muted}>
                  {nameOf(item, "location", language)}
                </Label>
              </RowView>
              <View
                style={{
                  height: 1,
                  backgroundColor: colors.line,
                  marginVertical: 4,
                }}
              />
              <RowView style={{ justifyContent: "space-between" }}>
                <View>
                  <Label style={{ fontSize: 12, color: colors.muted }}>
                    {tr("السعر من", "Starting from")}
                  </Label>
                  <Label
                    style={{
                      fontWeight: "800",
                      color: colors.blue,
                      fontSize: 17,
                    }}
                  >
                    {money(item.price_from, language)}
                  </Label>
                </View>
                <View>
                  <Label style={{ fontSize: 12, color: colors.muted }}>
                    {tr("التسليم", "Handover")}
                  </Label>
                  <Label style={{ fontSize: 13, fontWeight: "600" }}>
                    {dateText(item.handover_date, language)}
                  </Label>
                </View>
              </RowView>
            </View>
          </Pressable>
        )}
        ListEmptyComponent={
          d.loading ? <Busy /> : !d.error ? <StateMessage /> : undefined
        }
        ListFooterComponent={
          d.error ? (
            <StateMessage error={d.error} onRetry={d.reload} />
          ) : d.loading && d.rows.length ? (
            <Busy />
          ) : undefined
        }
      />
      <Options
        visible={!!filter}
        title={label}
        error={filter === "developer" ? dev.error : undefined}
        loading={filter === "developer" && dev.loading}
        onRetry={dev.reload}
        options={[{ value: "", label: tr("الكل", "All") }, ...options]}
        onClose={() => setFilter("")}
        onPick={(value) =>
          filter === "region"
            ? setRegion(value)
            : filter === "sale"
              ? setSale(value)
              : setDeveloper(value)
        }
      />
      {filter === "developer" && !!dev.error && (
        <StateMessage error={dev.error} onRetry={dev.reload} />
      )}
    </View>
  );
}
function DetailValue({
  value,
  depth = 0,
  labels = {},
}: {
  value: any;
  depth?: number;
  labels?: Record<string, string>;
}) {
  const { language } = useSession();
  const [limit, setLimit] = useState(15);
  if (value == null || value === "") return null;
  if (typeof value === "boolean")
    return (
      <Label>
        {text(language, value ? "نعم" : "لا", value ? "Yes" : "No")}
      </Label>
    );
  if (typeof value !== "object") {
    if (/^https?:\/\//.test(String(value))) return null;
    return (
      <Label>
        {String(value)
          .replace(/<[^>]+>/g, "")
          .replace(/#{2,}/g, "")}
      </Label>
    );
  }
  if (depth > 6) return null;
  const entries = Array.isArray(value)
    ? value.map((v: any, i: number) => [String(i + 1), v])
    : Object.entries(value);
  return (
    <View style={{ gap: 14 }}>
      {entries.slice(0, limit).map(([key, v]: any) => (
        <View
          key={key}
          style={{
            gap: 4,
            paddingBottom: 8,
            borderBottomWidth: depth === 0 ? 1 : 0,
            borderColor: colors.line,
          }}
        >
          {!Array.isArray(value) && (
            <Label style={{ fontSize: 12, color: colors.muted }}>
              {projectFieldLabel(key, language, labels)}
            </Label>
          )}
          <DetailValue value={v} depth={depth + 1} labels={labels} />
        </View>
      ))}
      {entries.length > limit && (
        <Button
          secondary
          label={text(language, "عرض المزيد", "Show more")}
          onPress={() => setLimit((n) => n + 20)}
        />
      )}
    </View>
  );
}
export function ProjectDetail({ id, back }: { id: string; back: () => void }) {
  const { language } = useSession();
  const tr = (a: string, e: string) => text(language, a, e);
  const d = useRead("/api/offplan/catalog/" + encodeURIComponent(id));
  const p = d.data?.project;
  const [section, setSection] = useState("project"),
    [photo, setPhoto] = useState(0),
    [error, setError] = useState<unknown>();
  const open = (value: unknown) => {
    const link = safeLink(value);
    if (link) void Linking.openURL(link).catch(setError);
  };
  const sections = [
    ["project", tr("نظرة عامة", "Overview")],
    ["payment_plan", tr("خطة السداد", "Payment plan")],
    ["units", tr("الوحدات", "Units")],
    ["files", tr("الملفات", "Files")],
  ];
  return (
    <View style={s.screen}>
      <Header title={tr("تفاصيل المشروع", "Project details")} back={back} />
      {d.loading ? (
        <Busy />
      ) : d.error ? (
        <StateMessage error={d.error} onRetry={d.reload} />
      ) : (
        p && (
          <ScrollView contentContainerStyle={{ paddingBottom: 30 }}>
            <ProjectImage uri={safeLink(p.images?.[photo])} height={265} />
            {p.images?.length > 1 && (
              <ScrollView
                horizontal
                contentContainerStyle={{ padding: 16, gap: 8 }}
              >
                {p.images.map((url: string, i: number) => (
                  <Pressable
                    key={i}
                    accessibilityRole="button"
                    accessibilityLabel={tr("صورة ", "Photo ") + (i + 1)}
                    onPress={() => setPhoto(i)}
                  >
                    <Image
                      source={{ uri: safeLink(url) }}
                      style={{
                        width: 72,
                        height: 54,
                        borderRadius: 9,
                        borderWidth: photo === i ? 3 : 0,
                        borderColor: colors.blue,
                      }}
                    />
                  </Pressable>
                ))}
              </ScrollView>
            )}
            <View style={s.body}>
              <Label
                style={{ fontSize: 27, lineHeight: 36, fontWeight: "800" }}
              >
                {nameOf(p, "name", language)}
              </Label>
              <Label style={s.muted}>
                {nameOf(p, "developer", language)} ·{" "}
                {nameOf(p, "location", language)}
              </Label>
              <Card>
                <Label style={s.muted}>{tr("السعر من", "Starting from")}</Label>
                <Label
                  style={{
                    color: colors.blue,
                    fontSize: 25,
                    fontWeight: "800",
                  }}
                >
                  {money(p.price_from, language)}
                </Label>
                <RowView style={{ justifyContent: "space-between" }}>
                  <Label>{tr("موعد التسليم", "Handover")}</Label>
                  <Label>{dateText(p.handover_date, language)}</Label>
                </RowView>
              </Card>
              {Number.isFinite(Number(p.lat)) &&
                Number.isFinite(Number(p.lng)) &&
                p.lat != null &&
                p.lng != null && (
                  <Button
                    secondary
                    icon="map-outline"
                    label={tr("الموقع على الخريطة", "View location on map")}
                    onPress={() =>
                      open(
                        "https://www.google.com/maps/search/?api=1&query=" +
                          encodeURIComponent(p.lat + "," + p.lng),
                      )
                    }
                  />
                )}
              <Label style={{ fontSize: 12, color: colors.muted }}>
                {tr(
                  "بيانات محفوظة من المصدر؛ السعر والتوفر يحتاجان تأكيد المطور قبل الحجز",
                  "Source snapshot. Confirm price and availability with the developer before booking.",
                )}
                {"\n"}
                {tr("آخر تحديث: ", "Updated: ")}
                {dateText(p.source_updated_at || p.source_synced_at, language)}
              </Label>
              {p.source_complete === false && (
                <Label style={{ color: "#94631B" }}>
                  {tr(
                    "بعض الأقسام غير متاحة من المصدر",
                    "Some sections are unavailable from the source",
                  )}
                </Label>
              )}
              <ScrollView
                horizontal
                showsHorizontalScrollIndicator={false}
                contentContainerStyle={{ gap: 8 }}
              >
                {sections.map(([v, l]) => (
                  <Chip
                    key={v}
                    label={l}
                    active={section === v}
                    onPress={() => setSection(v)}
                  />
                ))}
              </ScrollView>
              {section === "files" ? (
                <View style={{ gap: 12 }}>
                  <Label style={s.muted}>
                    {tr(
                      "المستندات بلغتها الأصلية",
                      "Documents are kept in their original language",
                    )}
                  </Label>
                  {(p.download_files || [])
                    .filter((f: Row) => !f.is_image)
                    .map((f: Row) => (
                      <Card key={f.asset_key}>
                        <RowView>
                          <Icon
                            name="document-text-outline"
                            color={colors.blue}
                          />
                          <Label style={{ flex: 1, fontWeight: "600" }}>
                            {f.name || tr("ملف المشروع", "Project document")}
                          </Label>
                        </RowView>
                        <Button
                          secondary
                          label={tr(
                            "فتح / تحميل الملف",
                            "Open / download file",
                          )}
                          onPress={() => open(f.download_url || f.view_url)}
                        />
                      </Card>
                    ))}
                  {!(p.download_files || []).some((f: Row) => !f.is_image) && (
                    <StateMessage
                      empty={tr(
                        "لا توجد مستندات محفوظة لهذا المشروع",
                        "No saved documents for this project",
                      )}
                    />
                  )}
                </View>
              ) : (
                <Card>
                  {displayProjectValue(projectSection(p, section, language)) ? (
                    <DetailValue
                      value={displayProjectValue(
                        projectSection(p, section, language),
                      )}
                      labels={p.arabic_labels || {}}
                    />
                  ) : (
                    <StateMessage
                      empty={tr(
                        "هذا القسم غير متاح بالمصدر",
                        "This section is unavailable from the source",
                      )}
                    />
                  )}
                </Card>
              )}
              {!!error && <StateMessage error={error} />}
            </View>
          </ScrollView>
        )
      )}
    </View>
  );
}
export function Profile() {
  const { language, setLanguage, employee, setEmployee, logout } = useSession();
  const tr = (a: string, e: string) => text(language, a, e);
  const push = usePush();
  const [name, setName] = useState(employee?.full_name || ""),
    [phone, setPhone] = useState(employee?.phone || ""),
    [busy, setBusy] = useState(false),
    [error, setError] = useState<unknown>(),
    [saved, setSaved] = useState(false);
  const save = async (body: Row) => {
    setBusy(true);
    setError(undefined);
    setSaved(false);
    try {
      await api("/api/me/profile", body, "PATCH");
      setEmployee({
        ...employee,
        ...body,
        ...(body.avatar ? { avatar_url: body.avatar } : {}),
      });
      setSaved(true);
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };
  const photo = async () => {
    try {
      const p = await ImagePicker.launchImageLibraryAsync({
        mediaTypes: ["images"],
        allowsEditing: true,
        aspect: [1, 1],
        quality: 0.35,
        base64: true,
      });
      if (p.canceled) return;
      const a = p.assets[0];
      if (!a.base64 || a.base64.length > 350000)
        throw new Error("Choose a smaller image");
      const mime = a.mimeType || "image/jpeg";
      if (!["image/jpeg", "image/png", "image/webp"].includes(mime))
        throw new Error("Unsupported photo format");
      await save({ avatar: `data:${mime};base64,` + a.base64 });
    } catch (e) {
      setError(e);
    }
  };
  return (
    <ScrollView
      contentContainerStyle={s.body}
      style={s.screen}
      keyboardShouldPersistTaps="handled"
    >
      <Label style={s.muted}>
        {tr("مساحتك في الصائب", "Your Al Saeb workspace")}
      </Label>
      <Label style={s.title}>{tr("حسابي", "My profile")}</Label>
      <Card style={{ alignItems: "center", paddingVertical: 26 }}>
        {employee?.avatar_url ? (
          <Image
            source={{ uri: employee.avatar_url }}
            style={{ width: 80, height: 80, borderRadius: 25 }}
          />
        ) : (
          <View
            style={{
              width: 80,
              height: 80,
              borderRadius: 25,
              backgroundColor: colors.navy,
              alignItems: "center",
              justifyContent: "center",
            }}
          >
            <Label style={{ fontSize: 27, color: "#fff", fontWeight: "700" }}>
              {String(employee?.full_name || "").slice(0, 2)}
            </Label>
          </View>
        )}
        <Label style={{ fontSize: 21, fontWeight: "800" }}>
          {employee?.full_name}
        </Label>
        <Label style={s.muted}>{employee?.email}</Label>
        <Button
          secondary
          label={tr("تغيير الصورة", "Change photo")}
          disabled={busy}
          onPress={() => void photo()}
        />
      </Card>
      <Card>
        <RowView style={{ justifyContent: "space-between" }}>
          <Label style={s.section}>{tr("لغة التطبيق", "App language")}</Label>
          <Button
            secondary
            label={language === "ar" ? "English" : "Arabic"}
            onPress={() => setLanguage(language === "ar" ? "en" : "ar")}
          />
        </RowView>
        <Field
          label={tr("الاسم", "Full name")}
          value={name}
          onChangeText={setName}
          maxLength={80}
        />
        <Field
          label={tr("رقم الهاتف", "Phone number")}
          value={phone}
          onChangeText={setPhone}
          keyboardType="phone-pad"
          maxLength={22}
        />
        <Button
          label={tr("حفظ التعديلات", "Save changes")}
          disabled={name.trim().length < 2}
          busy={busy}
          onPress={() => void save({ full_name: name.trim(), phone })}
        />
        {saved && (
          <Label style={{ color: colors.green }}>
            {tr("اتحفظت التعديلات", "Changes saved")}
          </Label>
        )}
      </Card>
      <Card>
        <Label style={s.section}>
          {tr("إشعارات الموبايل", "Mobile notifications")}
        </Label>
        <Label>
          {
            {
              ready: tr(
                "الجهاز مسجل لاستقبال تحويل الليد والتنبيهات",
                "This device is registered for lead assignments and work alerts",
              ),
              permission: tr(
                "فعّل الإشعارات عشان يوصلك الشغل والتطبيق مقفول",
                "Enable notifications for updates while the app is closed",
              ),
              denied: tr(
                "الإشعارات مقفولة من إعدادات الموبايل",
                "Notifications are disabled in your phone settings",
              ),
              error: tr(
                "تعذر تأكيد ربط الإشعارات جرب مرة تانية",
                "Could not confirm notification registration. Please retry.",
              ),
              unsupported: tr(
                "اختبار الإشعارات متاح في التطبيق المثبت على الموبايل",
                "Push notifications can be tested in the installed mobile app",
              ),
            }[push.status]
          }
        </Label>
        {push.status !== "unsupported" && (
          <Button
            busy={push.busy}
            label={tr("تفعيل / تحديث الربط", "Enable / refresh notifications")}
            onPress={() => void push.enable()}
          />
        )}
        {push.status === "denied" && Platform.OS !== "web" && (
          <Button
            secondary
            label={tr("فتح إعدادات الموبايل", "Open phone settings")}
            onPress={() => void Linking.openSettings().catch(setError)}
          />
        )}
        {push.status === "ready" && (
          <Button
            secondary
            busy={push.busy}
            label={tr(
              "إرسال إشعار اختبار لهذا الموبايل",
              "Send a test to this phone",
            )}
            onPress={() => void push.test()}
          />
        )}
        {push.received ? (
          <Label style={{ color: colors.green }}>
            {tr(
              "إشعار الاختبار وصل للتطبيق",
              "Test notification received by the app",
            )}
          </Label>
        ) : push.accepted ? (
          <Label>
            {tr(
              "مزود الإشعارات قبل الطلب افتح الإشعار لتأكيد الوصول",
              "The provider accepted the request. Open the notification to confirm receipt.",
            )}
          </Label>
        ) : null}
      </Card>
      <Button
        secondary
        icon="shield-checkmark-outline"
        label={tr("سياسة الخصوصية", "Privacy policy")}
        onPress={() =>
          void Linking.openURL(ORIGIN + "/privacy").catch(setError)
        }
      />
      <Button
        secondary
        icon="log-out-outline"
        label={tr("تسجيل الخروج", "Sign out")}
        onPress={() => void logout().catch(setError)}
      />
      {!!error && <StateMessage error={error} />}
      <Label style={{ ...s.muted, textAlign: "center" }}>AL SAEB · 3.0.0</Label>
    </ScrollView>
  );
}
