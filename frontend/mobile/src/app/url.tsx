import { Alert } from "react-native";
import { router } from "expo-router";
import TextAnalyzeForm from "../components/TextAnalyzeForm";
import { requestAnalysis } from "../api/client";

export default function Url() {
  const onSubmit = async (url: string) => {
    try {
      const id = await requestAnalysis("url", url);
      router.push({ pathname: "/result/[id]", params: { id } });
    } catch (e: unknown) {
      Alert.alert("요청 실패", e instanceof Error ? e.message : "분석 요청에 실패했어요.");
    }
  };

  return (
    <TextAnalyzeForm
      title="URL 검사"
      label={"의심되는 링크를\n붙여넣어 주세요"}
      subtitle="사이트에 들어가지 않고 안전하게 확인해요"
      placeholder="https://"
      keyboardType="url"
      buttonLabel="검사하기"
      warningsTitle="이런 링크는 특히 조심하세요"
      warnings={[
        "bit.ly 같은 짧은 주소",
        "은행·택배사 이름과 비슷한 가짜 주소",
        "앱(.apk) 설치를 요구하는 링크",
      ]}
      onSubmit={onSubmit}
    />
  );
}
