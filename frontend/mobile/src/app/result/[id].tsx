import { useEffect, useState } from "react";
import { View, Text, ActivityIndicator, StyleSheet, Alert, ScrollView, Linking } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useLocalSearchParams, router, Stack } from "expo-router";
import { waitForResult, AnalysisResult } from "../../api/client";
import ResultCard from "../../components/ResultCard";
import ScreenHeader from "../../components/ScreenHeader";
import GlassCard from "../../components/GlassCard";
import PrimaryButton from "../../components/PrimaryButton";
import { COLORS } from "../../theme";

export default function Result() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const [result, setResult] = useState<AnalysisResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    const controller = new AbortController();
    waitForResult(id, controller.signal)
      .then((r) => {
        if (cancelled) return;
        setResult(r);
        if (r.risk_level === "high") {
          Alert.alert("🚨 위험 경고", `${r.summary}\n\n${r.recommendation ?? ""}`);
        }
      })
      .catch((e) => !cancelled && setError(e.message));
    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [id]);

  return (
    <SafeAreaView style={styles.container}>
      <Stack.Screen options={{ headerShown: false }} />
      <ScreenHeader title="분석 결과" />

      {error ? (
        <View style={styles.center}>
          <GlassCard style={styles.msgCard}>
            <Text style={styles.errorTitle}>분석하지 못했어요</Text>
            <Text style={styles.errorText}>{error}</Text>
          </GlassCard>
        </View>
      ) : !result ? (
        <View style={styles.center}>
          <ActivityIndicator size="large" color={COLORS.mic} />
          <Text style={styles.loadingText}>분석 중이에요...</Text>
        </View>
      ) : (
        <ScrollView contentContainerStyle={styles.scroll}>
          <ResultCard result={result} />
        </ScrollView>
      )}

      <View style={styles.bottom}>
        <PrimaryButton
          label="처음으로"
          onPress={() => router.replace("/")}
          variant={result?.risk_level === "high" ? "secondary" : "primary"}
          style={{ flex: 1 }}
        />
        {result?.risk_level === "high" ? (
          <PrimaryButton label="112 신고하기" onPress={() => Linking.openURL("tel:112")} style={{ flex: 1 }} />
        ) : null}
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.bg },
  scroll: { padding: 24 },
  center: { flex: 1, alignItems: "center", justifyContent: "center", gap: 12, padding: 24 },
  loadingText: { fontSize: 16, color: "#8A8478" },
  msgCard: { padding: 22, alignSelf: "stretch", alignItems: "center", gap: 6 },
  errorTitle: { fontSize: 18, fontWeight: "700", color: COLORS.text },
  errorText: { fontSize: 14, color: "#B42318", textAlign: "center" },
  bottom: { flexDirection: "row", gap: 10, paddingHorizontal: 24, paddingBottom: 16, paddingTop: 8 },
});
