import { View, Text, Pressable, StyleSheet } from "react-native";
import { router } from "expo-router";
import Glass from "./Glass";
import { BackIcon } from "./Icons";

// 위쪽: 뒤로가기 동그라미 + 화면 이름 유리 칸 (실시간 화면과 같은 모양)
export default function ScreenHeader({ title }: { title: string }) {
  return (
    <View style={styles.top}>
      <Pressable
        onPress={() => (router.canGoBack() ? router.back() : router.replace("/"))}
        accessibilityRole="button"
        accessibilityLabel="뒤로가기"
      >
        <Glass kind="back">
          <BackIcon />
        </Glass>
      </Pressable>
      <Glass kind="pill">
        <Text style={styles.title} numberOfLines={1}>
          {title}
        </Text>
      </Glass>
    </View>
  );
}

const styles = StyleSheet.create({
  top: { flexDirection: "row", alignItems: "center", gap: 16, paddingHorizontal: 24, marginTop: 12 },
  title: {
    fontSize: 15,
    color: "#311515",
    paddingVertical: 8,
    paddingHorizontal: 6,
    textShadowColor: "rgba(0,0,0,0.2)",
    textShadowOffset: { width: 0, height: 3 },
    textShadowRadius: 4,
  },
});
