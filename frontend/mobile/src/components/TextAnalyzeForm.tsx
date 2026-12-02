import { useState } from "react";
import {
  Text,
  TextInput,
  Pressable,
  StyleSheet,
  KeyboardAvoidingView,
  Platform,
  KeyboardTypeOptions,
} from "react-native";

type Props = {
  label: string;
  placeholder: string;
  multiline?: boolean;
  keyboardType?: KeyboardTypeOptions;
  onSubmit: (value: string) => void;
};

export default function TextAnalyzeForm({
  label,
  placeholder,
  multiline = false,
  keyboardType = "default",
  onSubmit,
}: Props) {
  const [value, setValue] = useState("");
  const disabled = value.trim().length === 0;

  return (
    <KeyboardAvoidingView
      style={styles.container}
      behavior={Platform.OS === "ios" ? "padding" : undefined}
    >
      <Text style={styles.label}>{label}</Text>
      <TextInput
        style={[styles.input, multiline && styles.multiline]}
        value={value}
        onChangeText={setValue}
        placeholder={placeholder}
        multiline={multiline}
        keyboardType={keyboardType}
        autoCapitalize="none"
        autoCorrect={false}
      />
      <Pressable
        style={[styles.button, disabled && styles.buttonDisabled]}
        disabled={disabled}
        onPress={() => onSubmit(value.trim())}
      >
        <Text style={styles.buttonText}>분석하기</Text>
      </Pressable>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, padding: 20, gap: 14, backgroundColor: "#F5F7FA" },
  label: { fontSize: 16, fontWeight: "600" },
  input: {
    backgroundColor: "#fff",
    borderRadius: 12,
    padding: 14,
    fontSize: 15,
    borderWidth: 1,
    borderColor: "#E2E6EA",
  },
  multiline: { height: 180, textAlignVertical: "top" },
  button: {
    backgroundColor: "#2563EB",
    borderRadius: 12,
    padding: 16,
    alignItems: "center",
  },
  buttonDisabled: { backgroundColor: "#A5B4FC" },
  buttonText: { color: "#fff", fontSize: 16, fontWeight: "700" },
});
