import { useState } from "react";
import {
  View,
  Text,
  Pressable,
  StyleSheet,
  ScrollView,
  Animated,
  useWindowDimensions,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { router } from "expo-router";
import Svg, { Path, Circle, Rect } from "react-native-svg";
import Glass from "../components/Glass";
import MicButton from "../components/MicButton";
import { COLORS } from "../theme";

/*
  홈 화면 (디자인: 김도원)
  - 가장 급한 "실시간 통화 분석"을 맨 위 큰 카드로
  - 문자 / URL / 통화 녹음은 아래 작은 줄로
  - 화면이 좁으면 카드 너비가 줄어듦 (최대 354)
*/

const ICON = "rgba(31,11,11,0.45)";

function MessageIcon() {
  return (
    <Svg width={24} height={23} viewBox="-1 -1 38 37">
      <Path
        d="M18 0C27.941 0 36 7.41 36 16.55 36 25.69 27.941 33.1 18 33.1c-2.968 0-5.769-.66-8.237-1.83L1.958 34.615 3.655 26.548C1.362 23.77 0 20.306 0 16.55 0 7.41 8.059 0 18 0Z"
        fill="none"
        stroke={ICON}
        strokeWidth={2.4}
      />
      <Circle cx={11.3} cy={16.5} r={2} fill={ICON} />
      <Circle cx={18} cy={16.5} r={2} fill={ICON} />
      <Circle cx={24.7} cy={16.5} r={2} fill={ICON} />
    </Svg>
  );
}

function LinkIcon() {
  return (
    <Svg width={24} height={24} viewBox="0 0 24 24">
      <Path
        d="M10 14a4 4 0 0 0 5.66 0l3-3a4 4 0 0 0-5.66-5.66l-1 1M14 10a4 4 0 0 0-5.66 0l-3 3a4 4 0 0 0 5.66 5.66l1-1"
        fill="none"
        stroke={ICON}
        strokeWidth={1.9}
        strokeLinecap="round"
      />
    </Svg>
  );
}

function RecordIcon() {
  return (
    <Svg width={24} height={24} viewBox="0 0 24 24">
      <Rect
        x={5}
        y={3}
        width={14}
        height={18}
        rx={3}
        fill="none"
        stroke={ICON}
        strokeWidth={1.9}
      />
      <Path
        d="M9 9v6M12 7.5v9M15 10v4"
        stroke={ICON}
        strokeWidth={1.9}
        strokeLinecap="round"
      />
    </Svg>
  );
}

function Chevron() {
  return (
    <Svg width={8} height={14} viewBox="0 0 8 14">
      <Path
        d="M1 1l6 6-6 6"
        fill="none"
        stroke="rgba(31,11,11,0.3)"
        strokeWidth={1.8}
        strokeLinecap="round"
      />
    </Svg>
  );
}

const MENUS = [
  {
    href: "/sms",
    title: "문자 분석",
    desc: "받은 문자를 붙여넣어 스미싱 확인",
    Icon: MessageIcon,
  },
  {
    href: "/url",
    title: "URL 검사",
    desc: "의심 링크가 피싱 사이트인지 확인",
    Icon: LinkIcon,
  },
  {
    href: "/voice",
    title: "통화 녹음 분석",
    desc: "끝난 통화의 녹음 파일로 확인",
    Icon: RecordIcon,
  },
] as const;

export default function Home() {
  const { width } = useWindowDimensions();
  const cardWidth = Math.min(354, width - 48);
  const [pulse] = useState(() => new Animated.Value(1));
  const startLive = () => router.push("/live" as any);

  return (
    <SafeAreaView style={styles.container}>
      <ScrollView
        contentContainerStyle={styles.scroll}
        showsVerticalScrollIndicator={false}
      >
        <View style={styles.head}>
          <Text style={styles.logo}>피싱주의보</Text>
          <Text style={styles.h1}>의심 전화가 오면{"\n"}바로 눌러주세요</Text>
          <Text style={styles.sub}>
            스피커폰을 켜면 통화를 실시간으로 분석해요
          </Text>
        </View>

        {/* 실시간 통화 카드 */}
        <Glass kind="card" width={cardWidth} style={styles.live}>
          <View style={styles.tag}>
            <View style={styles.tagDot} />
            <Text style={styles.tagText}>가장 빠른 보호</Text>
          </View>
          <Text style={styles.liveTitle}>실시간 통화 분석</Text>
          <Text style={styles.liveDesc}>
            통화 중인 폰을 스피커폰으로 두고{"\n"}이 폰을 가까이 대주세요
          </Text>
          <View style={styles.mic}>
            <MicButton pulse={pulse} onPress={startLive} scale={0.3} />
          </View>
          <Pressable
            onPress={startLive}
            style={({ pressed }) => [
              styles.start,
              pressed && { transform: [{ scale: 0.98 }] },
            ]}
          >
            <Svg width={16} height={16} viewBox="0 0 16 16">
              <Circle
                cx={8}
                cy={8}
                r={6.5}
                fill="none"
                stroke="#fff"
                strokeWidth={1.6}
              />
              <Circle cx={8} cy={8} r={3} fill="#fff" />
            </Svg>
            <Text style={styles.startText}>지금 듣기 시작</Text>
          </Pressable>
        </Glass>

        {/* 받은 내용 확인하기 */}
        <Text style={styles.section}>받은 내용 확인하기</Text>
        {MENUS.map(({ href, title, desc, Icon }) => (
          <Pressable
            key={href}
            onPress={() => router.push(href as any)}
            style={styles.rowWrap}
          >
            <Glass kind="row" width={cardWidth} style={styles.row}>
              <View style={styles.icon}>
                <Icon />
              </View>
              <View style={{ flex: 1 }}>
                <Text style={styles.rowTitle}>{title}</Text>
                <Text style={styles.rowDesc}>{desc}</Text>
              </View>
              <Chevron />
            </Glass>
          </Pressable>
        ))}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.bg },
  scroll: { alignItems: "center", paddingBottom: 40 },
  head: { alignSelf: "stretch", paddingHorizontal: 30, paddingTop: 8 },
  logo: {
    fontSize: 13,
    fontWeight: "700",
    color: COLORS.glow,
    letterSpacing: 0.5,
  },
  h1: {
    fontSize: 24,
    fontWeight: "700",
    color: COLORS.text,
    marginTop: 6,
    lineHeight: 32,
  },
  sub: { fontSize: 14, color: "#A8A8A8", marginTop: 6 },

  live: {
    marginTop: 22,
    alignItems: "stretch",
    justifyContent: "flex-start",
    padding: 22,
  },
  tag: {
    flexDirection: "row",
    alignItems: "center",
    alignSelf: "flex-start",
    gap: 6,
    backgroundColor: "rgba(229,72,77,0.08)",
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: 99,
  },
  tagDot: {
    width: 7,
    height: 7,
    borderRadius: 4,
    backgroundColor: COLORS.danger,
  },
  tagText: { fontSize: 12, fontWeight: "600", color: COLORS.danger },
  liveTitle: {
    fontSize: 21,
    fontWeight: "700",
    color: COLORS.text,
    marginTop: 12,
  },
  liveDesc: { fontSize: 13.5, color: "#8A8478", marginTop: 5, lineHeight: 20 },
  mic: { flex: 1, alignItems: "center", justifyContent: "center" },
  start: {
    height: 46,
    borderRadius: 23,
    backgroundColor: "#EE8A4F",
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 8,
    shadowColor: "#EE8A4F",
    shadowOpacity: 0.35,
    shadowRadius: 5,
    shadowOffset: { width: 0, height: 4 },
    elevation: 4,
  },
  startText: { fontSize: 16, fontWeight: "700", color: "#fff" },

  section: {
    alignSelf: "stretch",
    paddingHorizontal: 30,
    paddingTop: 24,
    paddingBottom: 10,
    fontSize: 14,
    fontWeight: "600",
    color: "#8A8478",
  },
  rowWrap: { marginBottom: 12 },
  row: { flexDirection: "row", paddingHorizontal: 18, gap: 14 },
  icon: {
    width: 42,
    height: 42,
    borderRadius: 13,
    backgroundColor: "rgba(255,255,255,0.85)",
    alignItems: "center",
    justifyContent: "center",
    shadowColor: "#000",
    shadowOpacity: 0.12,
    shadowRadius: 2,
    shadowOffset: { width: 0, height: 2 },
    elevation: 2,
  },
  rowTitle: { fontSize: 16, fontWeight: "600", color: COLORS.text },
  rowDesc: { fontSize: 12.5, color: "#A8A8A8", marginTop: 2 },
});
