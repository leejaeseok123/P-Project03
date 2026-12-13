import type { AudioStreamOptions } from "expo-audio";
import { File } from "expo-file-system";
import { fetch } from "expo/fetch";
import { USE_MOCK, BASE_URL } from "./client";

/*
  [실시간 음성 전송 규칙 v1] 김도원
  - 마이크 스트림은 계속 유지하고 CHUNK_MS(1초)마다 WAV 파일을 교체해 보낸다.
  - 주소: POST {BASE_URL}/api/voice/chunk   (multipart/form-data)
      session_id  : 통화 1번(녹음 시작~정지)마다 새로 만드는 id
      chunk_index : 0, 1, 2, ... 보낸 순서
      is_last     : 마지막 조각이면 "true", 아니면 "false"
      file        : 녹음 조각
                    - Android/iPhone: WAV, PCM int16, mono, 요청 주파수 16kHz
                    - 실제 주파수가 다르면 WAV 헤더를 기준으로 서버에서 변환
  - 응답(JSON): { text?: string, score?: number }
      text  : 이 조각까지 새로 끝난 발화의 전사 (없으면 생략)
      score : 지금까지의 위험 점수 0~1 (아직 없으면 생략)
  - 발화 나누기(0.7초 침묵 / 최대 15초)는 서버가 조각을 이어 붙여서 한다.
*/

// 서버는 업로드 뒤에도 잠깐 응답을 열어 두어 완성된 전사문을 즉시 돌려준다.
export const CHUNK_MS = 1000;

export const VOICE_STREAM_OPTIONS: AudioStreamOptions = {
  sampleRate: 16000,
  channels: 1,
  encoding: "int16",
};

export type ChunkResult = {
  text?: string | null;
  utterances?: {
    utterance_id: number;
    text: string;
    end_reason?: string | null;
    metrics?: { inference_ms?: number; queue_ms?: number; segment_to_result_ms?: number; relay_wait_ms?: number };
  }[];
  score?: number;
  alert_stage?: "none" | "caution" | "emergency";
  risk_utterance_id?: number;
  risk_error?: string;
  analysis_status?: "pending" | "completed" | "partial";
};

export function newSessionId() {
  return `call-${Date.now().toString(36)}`;
}

export async function sendVoiceChunk(
  sessionId: string,
  index: number,
  uri: string,
  isLast: boolean,
): Promise<ChunkResult> {
  if (USE_MOCK) {
    await new Promise((r) => setTimeout(r, 300));
    const MOCK_LINES = [
      "여보세요, 서울중앙지검 수사관입니다.",
      "고객님 명의로 대포통장이 개설되었습니다.",
      "지금 바로 안전계좌로 이체하셔야 합니다.",
    ];
    return {
      text:
        index === 0 ? undefined : MOCK_LINES[(index - 1) % MOCK_LINES.length],
      // 위험도 표시 확인용: 1초마다 점수가 올라감 (안전 → 주의 → 위험)
      score: Math.min(0.95, 0.1 + index * 0.08),
    };
  }

  const form = new FormData();
  form.append("session_id", sessionId);
  form.append("chunk_index", String(index));
  form.append("is_last", String(isLast));
  form.append("file", new File(uri));

  console.info("[voice] sending chunk", { index, isLast });
  const startedAt = Date.now();
  const res = await fetch(`${BASE_URL}/api/voice/chunk`, { method: "POST", body: form });
  console.info("[voice] chunk response", {
    index,
    status: res.status,
    requestMs: Date.now() - startedAt,
  });
  if (res.status === 404) {
    throw new Error("음성을 받을 서버 기능이 아직 준비되지 않았어요. (HTTP 404)");
  }
  if (!res.ok) throw new Error(`chunk ${index} 전송 실패: ${res.status}`);
  const result: ChunkResult = await res.json();
  console.info("[voice] transcript response", {
    index,
    textChars: result.text?.length ?? 0,
    hasText: Boolean(result.text?.trim()),
    timings: result.utterances?.map((utterance) => ({
      id: utterance.utterance_id,
      endReason: utterance.end_reason,
      asrMs: utterance.metrics?.inference_ms,
      asrQueueMs: utterance.metrics?.queue_ms,
      relayWaitMs: utterance.metrics?.relay_wait_ms,
    })),
  });
  return result;
}
