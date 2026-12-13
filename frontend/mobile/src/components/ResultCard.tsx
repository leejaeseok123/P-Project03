import { View, Text, StyleSheet, DimensionValue } from "react-native";
import { AnalysisResult, RiskLevel } from "../api/client";
import GlassCard from "./GlassCard";
import { COLORS } from "../theme";

/*
  결과 카드 (디자인: 김도원)
  - 위험 배지 + 한 줄 결론 + 안전→위험 게이지(단계 위치) + 판단 이유 + 이렇게 하세요
  - 색 기준은 실시간 위험도 칸과 같음 (안전 초록 / 주의 주황 / 위험 빨강)
*/

const RISK: Record<RiskLevel, { label: string; color: string; pos: number | null }> = {
  high: { label: "위험", color: COLORS.danger, pos: 0.9 },
  medium: { label: "주의", color: COLORS.caution, pos: 0.5 },
  low: { label: "안전", color: COLORS.safe, pos: 0.1 },
  unknown: { label: "판정 보류", color: "#9A9488", pos: null },
};

export default function ResultCard({ result }: { result: AnalysisResult }) {
  const base = RISK[result.risk_level ?? "unknown"];
  const r =
    result.type === "voice" && result.risk_level === "unknown" ? { ...base, label: "무경보" } : base;

  return (
    <View style={{ gap: 8 }}>
      <GlassCard radius={26} style={styles.card}>
        <View style={[styles.badge, { backgroundColor: hexA(r.color, 0.1) }]}>
          <View style={[styles.dot, { backgroundColor: r.color, borderColor: hexA(r.color, 0.25) }]} />
          <Text style={[styles.badgeText, { color: r.color }]}>{r.label}</Text>
        </View>
        <Text style={[styles.summary, { color: result.risk_level === "high" ? "#C9363B" : COLORS.text }]}>
          {result.summary ?? "결과 요약이 없어요"}
        </Text>

        {r.pos != null ? (
          <View style={styles.gaugeWrap}>
            <View style={styles.gauge}>
              <View style={[styles.seg, { backgroundColor: COLORS.safe, borderTopLeftRadius: 5, borderBottomLeftRadius: 5 }]} />
              <View style={[styles.seg, { backgroundColor: COLORS.caution }]} />
              <View style={[styles.seg, { backgroundColor: COLORS.danger, borderTopRightRadius: 5, borderBottomRightRadius: 5 }]} />
              <View style={[styles.marker, { left: `${r.pos * 100}%` as DimensionValue }]} />
            </View>
            <View style={styles.gaugeLabels}>
              <Text style={styles.gaugeLabel}>안전</Text>
              <Text style={styles.gaugeLabel}>주의</Text>
              <Text style={styles.gaugeLabel}>위험</Text>
            </View>
          </View>
        ) : null}
      </GlassCard>

      {result.reasons.length > 0 ? (
        <>
          <Text style={styles.section}>이렇게 판단했어요</Text>
          <GlassCard style={styles.list}>
            {result.reasons.map((reason, i) => (
              <View key={`${i}-${reason}`} style={[styles.row, i === result.reasons.length - 1 && { borderBottomWidth: 0 }]}>
                <View style={[styles.num, { backgroundColor: hexA(r.color, 0.12) }]}>
                  <Text style={[styles.numText, { color: r.color }]}>{i + 1}</Text>
                </View>
                <Text style={styles.rowText}>{reason}</Text>
              </View>
            ))}
          </GlassCard>
        </>
      ) : null}

      {result.recommendation ? (
        <>
          <Text style={styles.section}>이렇게 하세요</Text>
          <View style={styles.tip}>
            <Text style={styles.tipText}>{result.recommendation}</Text>
          </View>
        </>
      ) : null}
    </View>
  );
}

// "#E5484D" + 투명도 → "rgba(...)"
function hexA(hex: string, a: number) {
  const h = hex.replace("#", "");
  const n = parseInt(h.length === 3 ? h.split("").map((c) => c + c).join("") : h, 16);
  return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${a})`;
}

const styles = StyleSheet.create({
  card: { padding: 22, alignItems: "center" },
  badge: { flexDirection: "row", alignItems: "center", gap: 8, paddingHorizontal: 16, paddingVertical: 7, borderRadius: 99 },
  dot: { width: 10, height: 10, borderRadius: 5, borderWidth: 3 },
  badgeText: { fontSize: 15, fontWeight: "700" },
  summary: { fontSize: 23, fontWeight: "700", marginTop: 12, textAlign: "center" },
  gaugeWrap: { alignSelf: "stretch", marginTop: 18 },
  gauge: { flexDirection: "row", height: 10 },
  seg: { flex: 1, height: 10 },
  marker: { position: "absolute", top: -6, width: 4, height: 22, marginLeft: -2, borderRadius: 2, backgroundColor: COLORS.text },
  gaugeLabels: { flexDirection: "row", justifyContent: "space-between", marginTop: 6 },
  gaugeLabel: { fontSize: 11, color: "#A8A8A8" },
  section: { fontSize: 13.5, fontWeight: "600", color: "#8A8478", marginTop: 14, paddingHorizontal: 6 },
  list: { paddingHorizontal: 16, paddingVertical: 4 },
  row: {
    flexDirection: "row",
    alignItems: "flex-start",
    gap: 10,
    paddingVertical: 11,
    borderBottomWidth: 1,
    borderBottomColor: "rgba(110,80,30,0.08)",
  },
  num: { width: 20, height: 20, borderRadius: 10, alignItems: "center", justifyContent: "center", marginTop: 1 },
  numText: { fontSize: 12, fontWeight: "700" },
  rowText: { fontSize: 14, color: COLORS.text, flex: 1, lineHeight: 20 },
  tip: { padding: 14, borderRadius: 16, backgroundColor: "rgba(208,128,37,0.07)" },
  tipText: { fontSize: 14, color: "#5C564C", lineHeight: 21 },
});
