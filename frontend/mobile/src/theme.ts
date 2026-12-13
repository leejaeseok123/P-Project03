// 피그마 값 그대로
export const COLORS = {
  bg: "#FFF9DF",                 // 배경
  glass: "#FFFBE7",              // 배경 위 흰색 25% (유리 버튼)
  glassActive: "#FFFDF3",        // 그 위 흰색 50% (선택된 탭)
  glow: "#D08025",               // 마이크 주변 빛
  mic: "#F0975F",                // 마이크 (67%)
  icon: "rgba(31,11,11,0.4)",    // 아이콘 #1F0B0B 40%
  iconLight: "rgba(31,11,11,0.3)",
  text: "#1E1A1A",
  subText: "#BCBCBC",
  danger: "#E5484D",
  caution: "#F2A33A",
  safe: "#3FA36B",
};

// 피그마 Drop shadow: X 0, Y 4, Blur 8, #000 25%
export const SHADOW = {
  shadowColor: "#000",
  shadowOpacity: 0.25,
  shadowRadius: 4,
  shadowOffset: { width: 0, height: 4 },
  elevation: 4,
};

// 선택된 탭: Y 4, Blur 4, 25%
export const SHADOW_SM = { ...SHADOW, shadowRadius: 2, elevation: 3 };

// 마이크 원판: Y 3, Blur 3, 20%
export const SHADOW_CIRCLE = { ...SHADOW, shadowOpacity: 0.2, shadowRadius: 1.5, shadowOffset: { width: 0, height: 3 }, elevation: 3 };
