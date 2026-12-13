import { View, Text, Pressable, StyleSheet, useWindowDimensions } from "react-native";
import { Ionicons } from "@expo/vector-icons";
import { router } from "expo-router";
import { MessageIcon } from "./Icons";
import Glass from "./Glass";
import { COLORS } from "../theme";

type Tab = "url" | "call" | "sms";

const TABS = [
  { key: "url", label: "URL", href: "/url" },
  { key: "call", label: "Call", href: "/live" },
  { key: "sms", label: "Message", href: "/sms" },
] as const;

function TabIcon({ tab }: { tab: Tab }) {
  if (tab === "sms") return <MessageIcon />;
  return (
    <Ionicons
      name={tab === "url" ? "link-outline" : "call-outline"}
      size={32}
      color={COLORS.icon}
    />
  );
}

// 피그마: 바 342 x 82 (유리) / 선택된 탭 79 x 64 (유리, 흰색 50%)
export default function BottomNav({ active }: { active: Tab }) {
  const { width } = useWindowDimensions();
  // 좁은 화면에서는 양옆 16pt 여백을 남기고 줄어듦 (최대 피그마 342)
  const barWidth = Math.min(342, width - 32);
  return (
    <Glass kind="bar" width={barWidth} style={styles.bar}>
      {TABS.map((t) => {
        const on = t.key === active;
        const content = (
          <>
            <TabIcon tab={t.key} />
            <Text style={styles.label}>{t.label}</Text>
          </>
        );
        return (
          <Pressable key={t.key} onPress={() => !on && router.replace(t.href as any)}>
            {on ? (
              <Glass kind="tab" style={styles.inner}>{content}</Glass>
            ) : (
              <View style={[styles.item, styles.inner]}>{content}</View>
            )}
          </Pressable>
        );
      })}
    </Glass>
  );
}

const styles = StyleSheet.create({
  bar: { flexDirection: "row", justifyContent: "space-around", alignSelf: "center" },
  item: { width: 79, height: 64, alignItems: "center", justifyContent: "center" },
  inner: { gap: 4 },
  label: { fontSize: 11, color: COLORS.icon },
});
