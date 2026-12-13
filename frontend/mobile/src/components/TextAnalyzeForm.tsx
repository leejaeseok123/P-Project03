import { useState } from "react";
import {
  View,
  Text,
  TextInput,
  Pressable,
  StyleSheet,
  KeyboardAvoidingView,
  ScrollView,
  Platform,
  KeyboardTypeOptions,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { Stack } from "expo-router";
import ScreenHeader from "./ScreenHeader";
import GlassCard from "./GlassCard";
import PrimaryButton from "./PrimaryButton";
import { COLORS } from "../theme";

/*
  문자·URL 입력 화면 공통 틀 (디자인: 김도원)
  기존 props(label, placeholder, multiline, keyboardType, onSubmit)는 그대로 쓰고
  화면 이름·안내 문구·예시·팁을 선택으로 추가
*/
type Props = {
  label: string; // 큰 제목
  placeholder: string;
  multiline?: boolean;
  keyboardType?: KeyboardTypeOptions;
  onSubmit: (value: string) => void;
  title?: string; // 위쪽 칸의 화면 이름
  subtitle?: string;
  buttonLabel?: string;
  example?: string; // "예시 넣어보기"로 채울 내용
  tip?: string; // 주황 팁 상자
  warnings?: string[]; // "이런 건 조심하세요" 목록
  warningsTitle?: string;
};

export default function TextAnalyzeForm({
  label,
  placeholder,
  multiline = false,
  keyboardType = "default",
  onSubmit,
  title = "분석",
  subtitle,
  buttonLabel = "분석하기",
  example,
  tip,
  warnings,
  warningsTitle = "이런 건 특히 조심하세요",
}: Props) {
  const [value, setValue] = useState("");
  const disabled = value.trim().length === 0;

  return (
    <SafeAreaView style={styles.container}>
      <Stack.Screen options={{ headerShown: false }} />
      <KeyboardAvoidingView
        style={{ flex: 1 }}
        behavior={Platform.OS === "ios" ? "padding" : undefined}
      >
        <ScreenHeader title={title} />
        <ScrollView contentContainerStyle={styles.scroll} keyboardShouldPersistTaps="handled">
          <Text style={styles.h1}>{label}</Text>
          {subtitle ? <Text style={styles.sub}>{subtitle}</Text> : null}

          <GlassCard style={[styles.box, multiline && styles.boxMulti]}>
            <TextInput
              style={[styles.input, multiline && styles.inputMulti]}
              value={value}
              onChangeText={setValue}
              placeholder={placeholder}
              placeholderTextColor="#B9B2A3"
              multiline={multiline}
              keyboardType={keyboardType}
              autoCapitalize="none"
              autoCorrect={false}
            />
            {multiline ? <Text style={styles.count}>{value.length}자</Text> : null}
          </GlassCard>

          {example ? (
            <View style={styles.chips}>
              <Pressable onPress={() => setValue(example)}>
                <GlassCard radius={99} style={styles.chip}>
                  <Text style={styles.chipText}>예시 넣어보기</Text>
                </GlassCard>
              </Pressable>
              {value ? (
                <Pressable onPress={() => setValue("")}>
                  <GlassCard radius={99} style={styles.chip}>
                    <Text style={styles.chipText}>지우기</Text>
                  </GlassCard>
                </Pressable>
              ) : null}
            </View>
          ) : null}

          {tip ? (
            <View style={styles.tip}>
              <Text style={styles.tipText}>
                <Text style={styles.tipBold}>TIP </Text>
                {tip}
              </Text>
            </View>
          ) : null}

          {warnings && warnings.length > 0 ? (
            <>
              <Text style={styles.section}>{warningsTitle}</Text>
              <GlassCard style={styles.list}>
                {warnings.map((w, i) => (
                  <View key={w} style={[styles.row, i === warnings.length - 1 && { borderBottomWidth: 0 }]}>
                    <View style={styles.mark}>
                      <Text style={styles.markText}>!</Text>
                    </View>
                    <Text style={styles.rowText}>{w}</Text>
                  </View>
                ))}
              </GlassCard>
            </>
          ) : null}
        </ScrollView>

        <View style={styles.bottom}>
          <PrimaryButton label={buttonLabel} disabled={disabled} onPress={() => onSubmit(value.trim())} />
        </View>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.bg },
  scroll: { paddingHorizontal: 24, paddingBottom: 24 },
  h1: { fontSize: 22, fontWeight: "700", color: COLORS.text, marginTop: 26, lineHeight: 30, paddingHorizontal: 6 },
  sub: { fontSize: 13.5, color: "#A8A8A8", marginTop: 6, paddingHorizontal: 6 },
  box: { marginTop: 20, paddingHorizontal: 16, paddingVertical: 4 },
  boxMulti: { paddingVertical: 14 },
  input: { fontSize: 15, color: COLORS.text, minHeight: 50 },
  inputMulti: { height: 170, textAlignVertical: "top", lineHeight: 22 },
  count: { textAlign: "right", fontSize: 12, color: "#B9B2A3" },
  chips: { flexDirection: "row", gap: 8, marginTop: 14 },
  chip: { paddingHorizontal: 12, paddingVertical: 7 },
  chipText: { fontSize: 12.5, color: "#8A8478" },
  tip: { marginTop: 16, padding: 14, borderRadius: 16, backgroundColor: "rgba(208,128,37,0.07)" },
  tipText: { fontSize: 12.5, color: "#8A8478", lineHeight: 19 },
  tipBold: { color: COLORS.glow, fontWeight: "700" },
  section: { fontSize: 13.5, fontWeight: "600", color: "#8A8478", marginTop: 26, marginBottom: 8, paddingHorizontal: 6 },
  list: { paddingHorizontal: 16, paddingVertical: 4 },
  row: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
    paddingVertical: 11,
    borderBottomWidth: 1,
    borderBottomColor: "rgba(110,80,30,0.08)",
  },
  mark: {
    width: 20,
    height: 20,
    borderRadius: 10,
    backgroundColor: "rgba(229,72,77,0.12)",
    alignItems: "center",
    justifyContent: "center",
  },
  markText: { fontSize: 12, fontWeight: "700", color: COLORS.danger },
  rowText: { fontSize: 14, color: COLORS.text, flex: 1 },
  bottom: { paddingHorizontal: 24, paddingBottom: 16, paddingTop: 8 },
});
