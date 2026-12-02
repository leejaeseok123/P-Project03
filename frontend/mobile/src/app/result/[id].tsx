import { useEffect, useState } from "react";
import {
  View,
  Text,
  ActivityIndicator,
  Pressable,
  StyleSheet,
  Alert,
  ScrollView,
} from "react-native";
import { useLocalSearchParams, router } from "expo-router";
import { waitForResult, AnalysisResult } from "../../api/client";
import ResultCard from "../../components/ResultCard";

export default function Result() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const [result, setResult] = useState<AnalysisResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    waitForResult(id)
      .then((r) => {
        if (cancelled) return;
        setResult(r);
        if (r.risk_level === "high") {
          Alert.alert(
            "🚨 위험 경고",
            `${r.summary}\n\n${r.recommendation ?? ""}`,
          );
        }
      })
      .catch((e) => !cancelled && setError(e.message));
    return () => {
      cancelled = true;
    };
  }, [id]);

  if (error) {
    return (
      <View style={styles.center}>
        <Text style={styles.errorText}>😢 {error}</Text>
      </View>
    );
  }

  if (!result) {
    return (
      <View style={styles.center}>
        <ActivityIndicator size="large" />
        <Text style={styles.loadingText}>분석 중이에요...</Text>
      </View>
    );
  }

  return (
    <ScrollView contentContainerStyle={styles.container}>
      <ResultCard result={result} />
      <Pressable style={styles.button} onPress={() => router.replace("/")}>
        <Text style={styles.buttonText}>처음으로</Text>
      </Pressable>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  center: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    gap: 12,
    backgroundColor: "#F5F7FA",
  },
  loadingText: { fontSize: 16, color: "#4B5563" },
  errorText: {
    fontSize: 16,
    color: "#DC2626",
    padding: 20,
    textAlign: "center",
  },
  container: { padding: 20, gap: 16, backgroundColor: "#F5F7FA", flexGrow: 1 },
  button: {
    backgroundColor: "#2563EB",
    borderRadius: 12,
    padding: 16,
    alignItems: "center",
  },
  buttonText: { color: "#fff", fontSize: 16, fontWeight: "700" },
});
