import { useState } from "react";
import { View, Text, Pressable, StyleSheet, Alert } from "react-native";
import * as DocumentPicker from "expo-document-picker";
import { router } from "expo-router";
import { requestAnalysis } from "../api/client";

export default function Voice() {
  const [file, setFile] = useState<DocumentPicker.DocumentPickerAsset | null>(
    null,
  );

  const pickFile = async () => {
    const result = await DocumentPicker.getDocumentAsync({
      type: "audio/*",
      copyToCacheDirectory: true,
    });
    if (!result.canceled) setFile(result.assets[0]);
  };

  return (
    <View style={styles.container}>
      <Text style={styles.label}>통화 녹음 파일을 선택해 주세요</Text>
      <Pressable style={styles.picker} onPress={pickFile}>
        <Text style={styles.pickerText}>
          {file ? `🎧 ${file.name}` : "+ 파일 선택 (WAV, MP3, M4A)"}
        </Text>
      </Pressable>
      <Pressable
        style={[styles.button, !file && styles.buttonDisabled]}
        disabled={!file}
        onPress={async () => {
          if (!file) return;
          try {
            const id = await requestAnalysis("voice", {
              uri: file.uri,
              name: file.name,
              mimeType: file.mimeType,
            });
            router.push({ pathname: "/result/[id]", params: { id } });
          } catch (e: any) {
            Alert.alert("요청 실패", e.message);
          }
        }}
      >
        <Text style={styles.buttonText}>분석하기</Text>
      </Pressable>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, padding: 20, gap: 14, backgroundColor: "#F5F7FA" },
  label: { fontSize: 16, fontWeight: "600" },
  picker: {
    backgroundColor: "#fff",
    borderRadius: 12,
    padding: 28,
    alignItems: "center",
    borderWidth: 1.5,
    borderColor: "#C7D2FE",
    borderStyle: "dashed",
  },
  pickerText: { fontSize: 15, color: "#4B5563" },
  button: {
    backgroundColor: "#2563EB",
    borderRadius: 12,
    padding: 16,
    alignItems: "center",
  },
  buttonDisabled: { backgroundColor: "#A5B4FC" },
  buttonText: { color: "#fff", fontSize: 16, fontWeight: "700" },
});
