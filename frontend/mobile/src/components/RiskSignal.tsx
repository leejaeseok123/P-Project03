import { View, Text, StyleSheet } from "react-native";
import Glass from "./Glass";
import { COLORS } from "../theme";

/*
  실시간 통화 위험도 표시 (작성: 김도원)
  - 실제 모델의 alert_stage(무경보/주의/비상)를 우선해서 표시한다.
  - score는 보정된 확률이 아니므로 백분율로 표시하지 않는다.
  - stage가 없는 이전/mock 응답에만 점수 기준을 적용한다.
*/

export type RiskLevel = "pending" | "safe" | "caution" | "danger";

export type AlertStage = "none" | "caution" | "emergency";

export function riskLevel(score?: number | null, stage?: AlertStage): RiskLevel {
  if (stage === "emergency") return "danger";
  if (stage === "caution") return "caution";
  if (stage === "none") return "safe";
  if (score == null || Number.isNaN(score)) return "pending";
  if (score >= 0.8) return "danger";
  if (score >= 0.5) return "caution";
  return "safe";
}

const LABEL: Record<RiskLevel, string> = {
  pending: "위험도 분석 중",
  safe: "위험 신호 없음",
  caution: "주의",
  danger: "위험",
};

const COLOR: Record<RiskLevel, string> = {
  pending: COLORS.subText,
  safe: COLORS.safe,
  caution: COLORS.caution,
  danger: COLORS.danger,
};

export default function RiskSignal({ score, stage, width }: { score?: number | null; stage?: AlertStage; width?: number }) {
  const level = riskLevel(score, stage);
  return (
    <Glass kind="pill" width={width} style={styles.row}>
      <View style={[styles.dot, { backgroundColor: COLOR[level] }]} />
      <Text style={[styles.label, level !== "pending" && { color: COLOR[level] }]}>
        {LABEL[level]}
      </Text>
      {(stage === "caution" || stage === "emergency") && (
        <Text style={styles.score}>{stage === "emergency" ? "2단계" : "1단계"}</Text>
      )}
    </Glass>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: "row", gap: 8 },
  dot: { width: 10, height: 10, borderRadius: 5 },
  label: { fontSize: 15, fontWeight: "600", color: COLORS.text },
  score: { fontSize: 13, color: COLORS.icon },
});
