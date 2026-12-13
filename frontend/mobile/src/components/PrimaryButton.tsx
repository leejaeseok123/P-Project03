import { Pressable, Text, StyleSheet, StyleProp, ViewStyle } from "react-native";

// 주황색 큰 버튼 (홈 "지금 듣기 시작"과 같은 모양)
export default function PrimaryButton({
  label,
  onPress,
  disabled = false,
  style,
  variant = "primary",
}: {
  label: string;
  onPress: () => void;
  disabled?: boolean;
  style?: StyleProp<ViewStyle>;
  variant?: "primary" | "secondary"; // secondary: 크림색 유리 버튼
}) {
  return (
    <Pressable
      onPress={onPress}
      disabled={disabled}
      accessibilityRole="button"
      style={({ pressed }) => [
        styles.btn,
        variant === "secondary" && styles.secondary,
        disabled && styles.disabled,
        pressed && !disabled && { transform: [{ scale: 0.98 }] },
        style,
      ]}
    >
      <Text style={[styles.text, variant === "secondary" && styles.secondaryText]}>{label}</Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  btn: {
    height: 54,
    borderRadius: 27,
    backgroundColor: "#EE8A4F",
    alignItems: "center",
    justifyContent: "center",
    shadowColor: "#EE8A4F",
    shadowOpacity: 0.35,
    shadowRadius: 5,
    shadowOffset: { width: 0, height: 4 },
    elevation: 4,
  },
  disabled: { backgroundColor: "#F3C4A5", shadowOpacity: 0 },
  text: { fontSize: 17, fontWeight: "700", color: "#fff" },
  secondary: {
    backgroundColor: "#FFFBE7",
    borderWidth: 1,
    borderColor: "rgba(255,255,255,0.9)",
    shadowColor: "#000",
    shadowOpacity: 0.14,
  },
  secondaryText: { color: "#1E1A1A" },
});
