import { useState } from "react";
import { View, Text, Pressable, StyleSheet, Alert, ScrollView } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import * as DocumentPicker from "expo-document-picker";
import { router, Stack } from "expo-router";
import Svg, { Path, Rect, Circle } from "react-native-svg";
import { requestAnalysis } from "../api/client";
import ScreenHeader from "../components/ScreenHeader";
import GlassCard from "../components/GlassCard";
import PrimaryButton from "../components/PrimaryButton";
import { COLORS } from "../theme";

function formatSize(bytes?: number) {
  if (!bytes) return "";
  return bytes >= 1024 * 1024 ? `${(bytes / 1024 / 1024).toFixed(1)}MB` : `${Math.ceil(bytes / 1024)}KB`;
}

export default function Voice() {
  const [file, setFile] = useState<DocumentPicker.DocumentPickerAsset | null>(null);
  const [sending, setSending] = useState(false);

  const pickFile = async () => {
    const result = await DocumentPicker.getDocumentAsync({
      type: "audio/*",
      copyToCacheDirectory: true,
    });
    if (!result.canceled) setFile(result.assets[0]);
  };

  const analyze = async () => {
    if (!file) return;
    setSending(true);
    try {
      const id = await requestAnalysis("voice", {
        uri: file.uri,
        name: file.name,
        mimeType: file.mimeType,
      });
      router.push({ pathname: "/result/[id]", params: { id } });
    } catch (e: unknown) {
      Alert.alert("요청 실패", e instanceof Error ? e.message : "분석 요청에 실패했어요.");
    } finally {
      setSending(false);
    }
  };

  return (
    <SafeAreaView style={styles.container}>
      <Stack.Screen options={{ headerShown: false }} />
      <ScreenHeader title="통화 녹음 분석" />
      <ScrollView contentContainerStyle={styles.scroll}>
        <Text style={styles.h1}>{"끝난 통화의\n녹음 파일을 올려주세요"}</Text>
        <Text style={styles.sub}>WAV · MP3 · M4A 파일</Text>

        <Pressable onPress={pickFile} style={({ pressed }) => [styles.drop, pressed && { opacity: 0.8 }]}>
          <GlassCard radius={20} style={styles.dropIcon}>
            <Svg width={28} height={28} viewBox="0 0 24 24">
              <Path
                d="M12 16V5M7.5 9.5 12 5l4.5 4.5M5 19h14"
                fill="none"
                stroke={COLORS.glow}
                strokeWidth={2}
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </Svg>
          </GlassCard>
          <Text style={styles.dropTitle}>{file ? "다른 파일 선택하기" : "녹음 파일 선택하기"}</Text>
          <Text style={styles.dropDesc}>파일 앱이나 음성 메모에서 골라요</Text>
        </Pressable>

        {file ? (
          <GlassCard radius={18} style={styles.file}>
            <Svg width={22} height={22} viewBox="0 0 24 24">
              <Rect x={5} y={3} width={14} height={18} rx={3} fill="none" stroke={COLORS.icon} strokeWidth={1.9} />
              <Path d="M9 9v6M12 7.5v9M15 10v4" stroke={COLORS.icon} strokeWidth={1.9} strokeLinecap="round" />
            </Svg>
            <View style={{ flex: 1 }}>
              <Text style={styles.fileName} numberOfLines={1}>
                {file.name}
              </Text>
              {file.size ? <Text style={styles.fileSize}>{formatSize(file.size)}</Text> : null}
            </View>
            <Svg width={18} height={18} viewBox="0 0 24 24">
              <Circle cx={12} cy={12} r={9} fill={COLORS.safe} />
              <Path d="m8 12 3 3 5-6" fill="none" stroke="#fff" strokeWidth={2} strokeLinecap="round" />
            </Svg>
          </GlassCard>
        ) : null}
      </ScrollView>

      <View style={styles.bottom}>
        <PrimaryButton label={sending ? "보내는 중…" : "분석하기"} disabled={!file || sending} onPress={analyze} />
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.bg },
  scroll: { paddingHorizontal: 24, paddingBottom: 24 },
  h1: { fontSize: 22, fontWeight: "700", color: COLORS.text, marginTop: 26, lineHeight: 30, paddingHorizontal: 6 },
  sub: { fontSize: 13.5, color: "#A8A8A8", marginTop: 6, paddingHorizontal: 6 },
  drop: {
    marginTop: 20,
    height: 240,
    borderRadius: 24,
    borderWidth: 2,
    borderStyle: "dashed",
    borderColor: "rgba(208,128,37,0.35)",
    backgroundColor: "rgba(255,255,255,0.35)",
    alignItems: "center",
    justifyContent: "center",
    gap: 12,
  },
  dropIcon: { width: 64, height: 64, alignItems: "center", justifyContent: "center" },
  dropTitle: { fontSize: 16, fontWeight: "600", color: COLORS.text },
  dropDesc: { fontSize: 12.5, color: "#A8A8A8" },
  file: { marginTop: 14, height: 64, flexDirection: "row", alignItems: "center", gap: 12, paddingHorizontal: 16 },
  fileName: { fontSize: 14, fontWeight: "600", color: COLORS.text },
  fileSize: { fontSize: 12, color: "#A8A8A8", marginTop: 2 },
  bottom: { paddingHorizontal: 24, paddingBottom: 16, paddingTop: 8 },
});
