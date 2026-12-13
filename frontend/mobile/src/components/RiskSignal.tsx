import { View, Text, StyleSheet } from "react-native";
import Glass from "./Glass";
import { COLORS } from "../theme";

/*
  실시간 통화 위험도 표시 (작성: 김도원)
  - 서버 응답의 score(0~1)를 단계로 바꿔서 유리 칸에 보여준다.
  - 기준은 문자 모델(sms_service.py)과 같게: 0.8 이상 위험, 0.5 이상 주의, 그 아래 안전
  - score가 아직 없으면 "분석 중"
*/

export type RiskLevel = "pending" | "safe" | "caution" | "danger";

export function riskLevel(score?: number | null): RiskLevel {
  if (score == null || Number.isNaN(score)) return "pending";
  if (score >= 0.8) return "danger";
  if (score >= 0.5) return "caution";
  return "safe";
}

const LABEL: Record<RiskLevel, string> = {
  pending: "위험도 분석 중",
  safe: "안전",
  caution: "주의",
  danger: "위험",
};

const COLOR: Record<RiskLevel, string> = {
  pending: COLORS.subText,
  safe: COLORS.safe,
  caution: COLORS.caution,
  danger: COLORS.danger,
};

export default function RiskSignal({ score, width }: { score?: number | null; width?: number }) {
  const level = riskLevel(score);
  return (
    <Glass kind="pill" width={width} style={styles.row}>
      <View style={[styles.dot, { backgroundColor: COLOR[level] }]} />
      <Text style={[styles.label, level !== "pending" && { color: COLOR[level] }]}>
        {LABEL[level]}
      </Text>
      {level !== "pending" && (
        <Text style={styles.score}>{Math.round((score as number) * 100)}%</Text>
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
