import { Alert } from "react-native";
import TextAnalyzeForm from "../components/TextAnalyzeForm";

export default function Sms() {
  return (
    <TextAnalyzeForm
      label="받은 문자를 붙여넣어 주세요"
      placeholder="예) [국외발신] 고객님 계정이 해외에서 로그인되었습니다..."
      multiline
      onSubmit={(text) => Alert.alert("입력 확인", text)}
    />
  );
}
