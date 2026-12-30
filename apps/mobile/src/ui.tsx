import React from "react";
import {
  ActivityIndicator,
  Image,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  View,
  TextStyle,
  ViewStyle,
  TextInputProps,
} from "react-native";
import { Ionicons } from "@expo/vector-icons";
import { LinearGradient } from "expo-linear-gradient";
import { useSession } from "./context";
import { friendlyError, text } from "./domain";
export const colors = {
  navy: "#122B45",
  blue: "#2563EB",
  ink: "#172B42",
  muted: "#718096",
  line: "#E4EAF1",
  bg: "#F5F7FB",
  white: "#FFFFFF",
  gold: "#B58A45",
  green: "#167858",
};
export function Label({
  children,
  style,
  lines,
}: {
  children: React.ReactNode;
  style?: TextStyle | TextStyle[];
  lines?: number;
}) {
  const { language } = useSession();
  return (
    <Text
      numberOfLines={lines}
      style={[
        {
          color: colors.ink,
          fontSize: 15,
          lineHeight: 23,
          textAlign: language === "ar" ? "right" : "left",
          writingDirection: language === "ar" ? "rtl" : "ltr",
        },
        style,
      ]}
    >
      {children}
    </Text>
  );
}
export function RowView({
  children,
  style,
}: {
  children: React.ReactNode;
  style?: ViewStyle | ViewStyle[];
}) {
  const { language } = useSession();
  return (
    <View
      style={[
        {
          flexDirection: language === "ar" ? "row-reverse" : "row",
          alignItems: "center",
          gap: 10,
        },
        style,
      ]}
    >
      {children}
    </View>
  );
}
export function Icon({
  name,
  size = 22,
  color = colors.ink,
}: {
  name: React.ComponentProps<typeof Ionicons>["name"];
  size?: number;
  color?: string;
}) {
  return <Ionicons name={name} size={size} color={color} />;
}
export function Button({
  label,
  onPress,
  secondary = false,
  busy = false,
  disabled = false,
  icon,
}: {
  label: string;
  onPress: () => void;
  secondary?: boolean;
  busy?: boolean;
  disabled?: boolean;
  icon?: React.ComponentProps<typeof Ionicons>["name"];
}) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      disabled={disabled || busy}
      onPress={onPress}
      style={({ pressed }) => [
        s.button,
        {
          backgroundColor: secondary ? colors.white : colors.blue,
          borderWidth: secondary ? 1 : 0,
          borderColor: colors.line,
          opacity: pressed || disabled || busy ? 0.65 : 1,
        },
      ]}
    >
      {busy ? (
        <ActivityIndicator color={secondary ? colors.blue : colors.white} />
      ) : icon ? (
        <Icon
          name={icon}
          color={secondary ? colors.ink : colors.white}
          size={18}
        />
      ) : null}
      <Label
        style={{
          fontWeight: "700",
          color: secondary ? colors.ink : colors.white,
          textAlign: "center",
        }}
      >
        {label}
      </Label>
    </Pressable>
  );
}
export function Field(props: TextInputProps & { label?: string }) {
  const { language } = useSession();
  return (
    <View style={{ gap: 7 }}>
      {props.label && (
        <Label style={{ fontWeight: "600" }}>{props.label}</Label>
      )}
      <TextInput
        {...props}
        accessibilityLabel={
          props.accessibilityLabel || props.label || props.placeholder
        }
        placeholderTextColor={colors.muted}
        style={[
          s.field,
          { textAlign: language === "ar" ? "right" : "left" },
          props.style,
        ]}
      />
    </View>
  );
}
export function Chip({
  label,
  active,
  onPress,
}: {
  label: string;
  active?: boolean;
  onPress: () => void;
}) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ selected: !!active }}
      onPress={onPress}
      style={[
        s.chip,
        active && { backgroundColor: colors.navy, borderColor: colors.navy },
      ]}
    >
      <Label
        style={{
          fontSize: 13,
          fontWeight: "600",
          color: active ? "#fff" : colors.muted,
        }}
      >
        {label}
      </Label>
    </Pressable>
  );
}
export function Card({
  children,
  style,
}: {
  children: React.ReactNode;
  style?: ViewStyle;
}) {
  return <View style={[s.card, style]}>{children}</View>;
}
export function StateMessage({
  error,
  empty,
  onRetry,
}: {
  error?: unknown;
  empty?: string;
  onRetry?: () => void;
}) {
  const { language } = useSession();
  return (
    <View style={{ padding: 24, gap: 14, alignItems: "center" }}>
      <Icon
        name={error ? "cloud-offline-outline" : "search-outline"}
        size={34}
        color={colors.muted}
      />
      <Label style={{ textAlign: "center", color: colors.muted }}>
        {error
          ? friendlyError(error, language)
          : empty || text(language, "لا توجد نتائج", "No results yet")}
      </Label>
      {onRetry && (
        <Button
          secondary
          label={text(language, "إعادة المحاولة", "Try again")}
          onPress={onRetry}
        />
      )}
    </View>
  );
}
export function ProjectImage({
  uri,
  height = 190,
}: {
  uri?: string;
  height?: number;
}) {
  const [failed, setFailed] = React.useState(false);
  React.useEffect(() => setFailed(false), [uri]);
  return uri && !failed ? (
    <Image
      accessibilityLabel=""
      source={{ uri }}
      style={{ width: "100%", height, backgroundColor: "#DFE7EC" }}
      onError={() => setFailed(true)}
      resizeMode="cover"
    />
  ) : (
    <LinearGradient
      colors={["#BED3DC", "#6C919F", "#244B61"]}
      style={{ height, alignItems: "center", justifyContent: "center" }}
    >
      <View style={{ flexDirection: "row", alignItems: "flex-end", gap: 8 }}>
        {[95, 140, 115].map((h, i) => (
          <View
            key={i}
            style={{
              width: 58,
              height: h,
              backgroundColor: i === 1 ? "#F0E7D8" : "#D6DEDF",
              borderTopLeftRadius: 10,
              borderTopRightRadius: 10,
              padding: 10,
              gap: 8,
            }}
          >
            {[0, 1, 2, 3].map((j) => (
              <View
                key={j}
                style={{ height: 12, backgroundColor: "#618392", opacity: 0.6 }}
              />
            ))}
          </View>
        ))}
      </View>
    </LinearGradient>
  );
}
export const s = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.bg },
  body: { padding: 20, gap: 16, paddingBottom: 28 },
  card: {
    backgroundColor: colors.white,
    borderRadius: 20,
    borderWidth: 1,
    borderColor: colors.line,
    padding: 18,
    gap: 12,
  },
  button: {
    minHeight: 48,
    borderRadius: 13,
    paddingHorizontal: 18,
    paddingVertical: 11,
    alignItems: "center",
    justifyContent: "center",
    flexDirection: "row",
    gap: 8,
  },
  field: {
    minHeight: 50,
    borderRadius: 13,
    paddingHorizontal: 15,
    paddingVertical: 12,
    borderWidth: 1,
    borderColor: colors.line,
    backgroundColor: colors.white,
    color: colors.ink,
    fontSize: 16,
  },
  chip: {
    minHeight: 42,
    borderRadius: 12,
    paddingHorizontal: 15,
    paddingVertical: 9,
    borderWidth: 1,
    borderColor: colors.line,
    backgroundColor: colors.white,
    justifyContent: "center",
  },
  title: {
    fontSize: 29,
    lineHeight: 38,
    fontWeight: "800",
    letterSpacing: -0.5,
  },
  muted: { fontSize: 13, color: colors.muted },
  section: { fontSize: 18, fontWeight: "700" },
  bottom: {
    paddingHorizontal: 22,
    paddingTop: 10,
    paddingBottom: 10,
    borderTopWidth: 1,
    borderColor: colors.line,
    backgroundColor: colors.white,
    flexDirection: "row",
    justifyContent: "space-around",
  },
  nav: {
    minWidth: 80,
    minHeight: 52,
    alignItems: "center",
    justifyContent: "center",
    gap: 4,
    borderRadius: 14,
  },
});
