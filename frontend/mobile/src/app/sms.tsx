import { Alert } from "react-native";
import { router } from "expo-router";
import TextAnalyzeForm from "../components/TextAnalyzeForm";
import { requestAnalysis } from "../api/client";

export default function Sms() {
  const onSubmit = async (text: string) => {
    try {
      const id = await requestAnalysis("sms", text);
      router.push({ pathname: "/result/[id]", params: { id } });
    } catch (e: unknown) {
      Alert.alert("요청 실패", e instanceof Error ? e.message : "분석 요청에 실패했어요.");
    }
  };

  return (
    <TextAnalyzeForm
      title="문자 분석"
      label={"받은 문자를\n그대로 붙여넣어 주세요"}
      subtitle="링크는 누르지 말고 복사만 해주세요"
      placeholder="예) [국외발신] 고객님 계정이 해외에서 로그인되었습니다..."
      multiline
      example="엄마 나 폰 액정이 깨져서 임시폰으로 연락해 급하게 문화상품권 10만원짜리 3장만 사서 핀번호 보내줘"
      tip="보낸 번호보다 내용을 봐요. 가족·지인 사칭, 송금·상품권 요구, 앱 설치 유도를 찾아요."
      onSubmit={onSubmit}
    />
  );
}
