import { Alert } from "react-native";
import { router } from "expo-router";
import TextAnalyzeForm from "../components/TextAnalyzeForm";
import { requestAnalysis } from "../api/client";

export default function Sms() {
  const onSubmit = async (text: string) => {
    try {
      const id = await requestAnalysis("sms", text);
      router.push({ pathname: "/result/[id]", params: { id } });
    } catch (e: any) {
      Alert.alert("요청 실패", e.message);
    }
  };

  return (
    <TextAnalyzeForm
      label="받은 문자를 붙여넣어 주세요"
      placeholder="예) [국외발신] 고객님 계정이 해외에서 로그인되었습니다..."
      multiline
      onSubmit={onSubmit}
    />
  );
}
