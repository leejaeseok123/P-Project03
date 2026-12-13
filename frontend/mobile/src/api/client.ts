import { File } from "expo-file-system";
import { fetch } from "expo/fetch";

export const USE_MOCK = process.env.EXPO_PUBLIC_USE_MOCK === "true";
export const BASE_URL = (process.env.EXPO_PUBLIC_API_URL ?? "")
  .trim()
  .replace(/\/+$/, "");

function backendUrl(path: string) {
  if (!BASE_URL) throw new Error("분석 서버 연결 설정이 필요합니다.");
  return `${BASE_URL}${path}`;
}

export type AnalysisType = "voice" | "sms" | "url";
export type RiskLevel = "low" | "medium" | "high" | "unknown";
export type AnalysisStatus = "pending" | "processing" | "completed" | "failed";

export type AnalysisResult = {
  id: string;
  type: AnalysisType;
  status: AnalysisStatus;
  risk_level: RiskLevel | null;
  summary: string | null;
  reasons: string[];
  recommendation: string | null;
  error?: string | null;
};

export type VoiceFile = { uri: string; name: string; mimeType?: string };

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

// ---------- 가짜 서버 ----------
const mockStore: Record<string, { result: AnalysisResult; readyAt: number }> =
  {};

function makeMockResult(
  id: string,
  type: AnalysisType,
  input: string,
): AnalysisResult {
  const risky =
    type === "voice" ||
    /엄마|검찰|송금|계좌|상품권|인증번호|택배|http/.test(input);

  if (risky) {
    return {
      id,
      type,
      status: "completed",
      risk_level: "high",
      summary:
        type === "voice"
          ? "보이스피싱 의심"
          : type === "sms"
            ? "스미싱 의심"
            : "피싱 사이트 의심",
      reasons: ["기관 사칭", "송금 요구"],
      recommendation: "송금을 멈추고 해당 기관의 공식 번호로 직접 확인하세요.",
    };
  }
  return {
    id,
    type,
    status: "completed",
    risk_level: "low",
    summary: "위험 요소가 발견되지 않았어요",
    reasons: [],
    recommendation: "그래도 의심되면 링크를 누르거나 개인정보를 보내지 마세요.",
  };
}

async function mockRequest(type: AnalysisType, input: string) {
  const id = `mock-${Date.now()}`;
  mockStore[id] = {
    result: makeMockResult(id, type, input),
    readyAt: Date.now() + 2000,
  };
  return id;
}

async function mockGetResult(id: string): Promise<AnalysisResult> {
  const item = mockStore[id];
  if (!item) throw new Error("결과를 찾을 수 없어요");
  if (Date.now() < item.readyAt)
    return { ...item.result, status: "processing" };
  return item.result;
}

// ---------- 진짜 서버 ----------
async function realRequest(type: AnalysisType, input: string | VoiceFile) {
  let res: Response;
  if (type === "voice") {
    const file = input as VoiceFile;
    const form = new FormData();
    form.append("file", new File(file.uri));
    res = await fetch(backendUrl("/api/voice"), { method: "POST", body: form });
  } else {
    const body = type === "sms" ? { text: input } : { url: input };
    res = await fetch(backendUrl(`/api/${type}`), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  }
  if (!res.ok) throw new Error(`서버 오류 (${res.status})`);
  const data = await res.json();
  return data.id as string;
}

async function realGetResult(id: string, signal?: AbortSignal): Promise<AnalysisResult> {
  const res = await fetch(backendUrl(`/api/result/${encodeURIComponent(id)}`), { signal });
  if (!res.ok) throw new Error(`서버 오류 (${res.status})`);
  return res.json();
}

// ---------- 화면에서 쓰는 함수 ----------
export function requestAnalysis(type: AnalysisType, input: string | VoiceFile) {
  if (USE_MOCK)
    return mockRequest(type, typeof input === "string" ? input : input.name);
  return realRequest(type, input);
}

export async function waitForResult(id: string, signal?: AbortSignal): Promise<AnalysisResult> {
  const startedAt = Date.now();
  while (true) {
    if (signal?.aborted) throw new Error("결과 조회가 취소되었습니다.");
    const r = USE_MOCK ? await mockGetResult(id) : await realGetResult(id, signal);
    if (r.status === "failed")
      throw new Error(r.error || "분석에 실패했습니다. 다시 시도해 주세요.");
    if (r.status === "completed") return r;
    // 업로드 음성은 별도 STT 작업을 거쳐 텍스트 분석보다 오래 걸릴 수 있다.
    const timeoutMs = r.type === "voice" ? 15 * 60 * 1000 : 60 * 1000;
    if (Date.now() - startedAt >= timeoutMs)
      throw new Error("분석이 너무 오래 걸려요. 잠시 후 다시 시도해 주세요.");
    await sleep(1500);
  }
}
