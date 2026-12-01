import { Alert } from "react-native";
import TextAnalyzeForm from "../components/TextAnalyzeForm";

export default function Url() {
  return (
    <TextAnalyzeForm
      label="의심되는 링크를 붙여넣어 주세요"
      placeholder="예) https://example.com"
      keyboardType="url"
      onSubmit={(url) => Alert.alert("입력 확인", url)}
    />
  );
}
