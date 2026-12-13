import { View, StyleProp, ViewStyle } from "react-native";
import { ReactNode } from "react";
import { COLORS } from "../theme";

// 크기가 자유로운 유리 카드 (입력 칸, 결과 카드 등)
// 홈/실시간 화면의 유리와 같은 색·테두리·그림자 규칙을 따름
export default function GlassCard({
  children,
  style,
  radius = 22,
}: {
  children?: ReactNode;
  style?: StyleProp<ViewStyle>;
  radius?: number;
}) {
  return (
    <View
      style={[
        {
          backgroundColor: COLORS.glass,
          borderRadius: radius,
          borderWidth: 1,
          borderColor: "rgba(255,255,255,0.9)",
          borderBottomColor: "rgba(110,80,30,0.12)",
          shadowColor: "#000",
          shadowOpacity: 0.16,
          shadowRadius: 4,
          shadowOffset: { width: 0, height: 4 },
          elevation: 4,
        },
        style,
      ]}
    >
      {children}
    </View>
  );
}
