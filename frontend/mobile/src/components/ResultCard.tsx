import { View, Text, StyleSheet } from "react-native";
import { AnalysisResult } from "../api/client";

const RISK = {
  high: { label: "위험", color: "#DC2626", bg: "#FEF2F2", icon: "🚨" },
  medium: { label: "주의", color: "#D97706", bg: "#FFFBEB", icon: "⚠️" },
  low: { label: "안전", color: "#16A34A", bg: "#F0FDF4", icon: "✅" },
  unknown: { label: "판정 보류", color: "#6B7280", bg: "#F3F4F6", icon: "❔" },
};

export default function ResultCard({ result }: { result: AnalysisResult }) {
  const r = RISK[result.risk_level ?? "unknown"];

  return (
    <View
      style={[styles.card, { backgroundColor: r.bg, borderColor: r.color }]}
    >
      <Text style={[styles.badge, { color: r.color }]}>
        {r.icon} {r.label}
      </Text>
      <Text style={styles.summary}>
        {result.summary ?? "결과 요약이 없어요"}
      </Text>

      {result.reasons.length > 0 && (
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>판단 이유</Text>
          {result.reasons.map((reason) => (
            <Text key={reason} style={styles.body}>
              • {reason}
            </Text>
          ))}
        </View>
      )}

      {result.recommendation && (
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>이렇게 하세요</Text>
          <Text style={styles.body}>{result.recommendation}</Text>
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  card: { borderRadius: 16, borderWidth: 1.5, padding: 20, gap: 12 },
  badge: { fontSize: 16, fontWeight: "700" },
  summary: { fontSize: 22, fontWeight: "700", color: "#111827" },
  section: { gap: 4, marginTop: 4 },
  sectionTitle: { fontSize: 14, fontWeight: "600", color: "#6B7280" },
  body: { fontSize: 16, color: "#1F2937", lineHeight: 22 },
});
