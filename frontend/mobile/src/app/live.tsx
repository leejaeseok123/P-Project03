import { useEffect, useRef, useState } from "react";
import {
  View,
  Text,
  Pressable,
  StyleSheet,
  Animated,
  Alert,
  Modal,
  ScrollView,
  Vibration,
  useWindowDimensions,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { router } from "expo-router";
import { useAudioStream, AudioModule, setAudioModeAsync } from "expo-audio";
import MicButton from "../components/MicButton";
import Glass from "../components/Glass";
import { BackIcon } from "../components/Icons";
import RiskSignal, { riskLevel, type AlertStage } from "../components/RiskSignal";
import { COLORS } from "../theme";
import {
  CHUNK_MS,
  VOICE_STREAM_OPTIONS,
  newSessionId,
  sendVoiceChunk,
} from "../api/voiceChunk";

function formatTime(sec: number) {
  return `${String(Math.floor(sec / 60)).padStart(2, "0")}:${String(sec % 60).padStart(2, "0")}`;
}

// 원판(264x255)이 다 보이도록 필요한 최소 공간
const MIC_NEED_W = 344;
const MIC_NEED_H = 300;

export default function Live() {
  const { width: screenW, height: screenH } = useWindowDimensions();
  const [centerSize, setCenterSize] = useState({ w: 0, h: 0 });
  // 가운데 칸 크기를 재서 마이크를 그 안에 맞게 줄임 (큰 화면에서는 피그마 크기 그대로)
  const micScale = centerSize.h
    ? Math.max(
        0.55,
        Math.min(1, centerSize.h / MIC_NEED_H, centerSize.w / MIC_NEED_W),
      )
    : 1;
  // 위쪽 Listening 칸: 뒤로가기(50) + 간격(19) + 왼쪽 여백(33) + 오른쪽 여백(16)을 뺀 만큼까지
  const pillWidth = Math.min(204, screenW - 33 - 50 - 19 - 16);
  const compact = screenH < 760; // 작은 화면이면 아래 여백 줄이기
  const { stream } = useAudioStream(VOICE_STREAM_OPTIONS);
  const [isRecording, setIsRecording] = useState(false);
  const [seconds, setSeconds] = useState(0);
  const [sentCount, setSentCount] = useState(0);
  const [transcripts, setTranscripts] = useState<string[]>([]);
  const [showTranscript, setShowTranscript] = useState(false);
  const [lastError, setLastError] = useState("");
  const [riskScore, setRiskScore] = useState<number | null>(null);
  const [alertStage, setAlertStage] = useState<AlertStage>();
  const lastRiskUtterance = useRef(0);
  const utteranceTexts = useRef(new Map<number, string>());
  const level = riskLevel(riskScore, alertStage);
  const [pulse] = useState(() => new Animated.Value(1));
  const runningRef = useRef(false); // 정지 버튼을 누르면 false → 반복이 멈춤
  const sessionRef = useRef<string | null>(null);
  const loopActiveRef = useRef(false);
  const recordTaskRef = useRef<Promise<void> | null>(null);
  const leavingRef = useRef(false);
  const transcript = transcripts.join("\n\n");

  useEffect(() => {
    if (!isRecording) return;
    const timer = setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => clearInterval(timer);
  }, [isRecording]);

  useEffect(() => {
    if (!isRecording) {
      pulse.setValue(1);
      return;
    }
    const loop = Animated.loop(
      Animated.sequence([
        Animated.timing(pulse, {
          toValue: 1.06,
          duration: 1000,
          useNativeDriver: true,
        }),
        Animated.timing(pulse, {
          toValue: 1,
          duration: 1000,
          useNativeDriver: true,
        }),
      ]),
    );
    loop.start();
    return () => loop.stop();
  }, [isRecording, pulse]);

  // 위험 단계로 올라가는 순간 진동 한 번
  useEffect(() => {
    if (level === "danger") Vibration.vibrate(500);
  }, [level]);

  // 화면을 나가면 반복 멈추기
  useEffect(() => {
    leavingRef.current = false;
    return () => {
      leavingRef.current = true;
      runningRef.current = false;
      sessionRef.current = null;
      stream.stop();
    };
  }, [stream]);

  const goBack = async () => {
    if (leavingRef.current) return;
    leavingRef.current = true;
    runningRef.current = false;
    setIsRecording(false);
    // 마지막 파일을 닫아 전송한 뒤 화면을 나가야 세션도 정상 종료된다.
    await recordTaskRef.current;
    if (router.canGoBack()) router.back();
    else router.replace("/");
  };

  // 다음 파일 교체 시점까지 기다리되, 정지를 누르면 바로 깨어나기
  const waitChunk = async () => {
    const start = Date.now();
    while (runningRef.current && Date.now() - start < CHUNK_MS) {
      await new Promise((r) => setTimeout(r, 100));
    }
  };

  // 마이크는 세션 내내 유지하고 WAV 파일만 교체한다.
  const recordLoop = async (sessionId: string) => {
    let index = 0;
    await stream.start();
    try {
      while (runningRef.current) {
        await stream.startFileRecordingAsync({ format: "wav" });
        await waitChunk();
        const audio = await stream.stopFileRecordingAsync();

        const uri = audio.uri;
        const isLast = !runningRef.current;
        const myIndex = index++;
        console.info("[voice] captured chunk", {
          index: myIndex,
          audioMs: Math.round(audio.duration * 1000),
          sampleRate: audio.sampleRate,
          channels: audio.channels,
        });
        if (uri) {
          // 기다리지 않고 보내기 → 바로 다음 녹음 시작 (끊기는 시간 최소화)
          sendVoiceChunk(sessionId, myIndex, uri, isLast)
            .then((r) => {
              if (sessionRef.current !== sessionId) return;
              setLastError(r.risk_error ?? (r.analysis_status === "partial" ? "일부 발화 분석이 누락됐어요. 새 녹음으로 다시 확인해 주세요." : ""));
              setSentCount((c) => c + 1);
              const text = r.text?.trim();
              if (r.utterances?.length) {
                for (const utterance of r.utterances) utteranceTexts.current.set(utterance.utterance_id, utterance.text);
                setTranscripts([...utteranceTexts.current.entries()].sort(([a], [b]) => a - b).map(([, value]) => value));
              } else if (text) setTranscripts((previous) => [...previous, text]);
              if ((r.risk_utterance_id ?? 0) >= lastRiskUtterance.current) {
                if (typeof r.score === "number") setRiskScore(r.score);
                if (r.alert_stage) setAlertStage(r.alert_stage);
                lastRiskUtterance.current = r.risk_utterance_id ?? lastRiskUtterance.current;
              }
            })
            .catch((e) => {
              if (sessionRef.current !== sessionId) return;
              console.warn("[voice] upload failed", e);
              setLastError(
                e instanceof Error ? e.message : "음성 전송에 실패했어요.",
              );
            });
        }
      }
    } finally {
      stream.stop();
    }
  };

  const toggleRecording = async () => {
    if (leavingRef.current) return;
    if (isRecording) {
      console.info("[voice] recording stopped");
      runningRef.current = false; // 지금 녹음 중인 조각까지 보내고 멈춤
      setIsRecording(false);
      return;
    }
    // 이전 WAV 파일의 정리가 끝나기 전에는 새 녹음 세션을 열지 않기
    if (loopActiveRef.current) return;
    const { granted } = await AudioModule.requestRecordingPermissionsAsync();
    if (leavingRef.current) return;
    if (!granted) {
      Alert.alert(
        "마이크 권한이 필요해요",
        "설정에서 마이크 권한을 허용해 주세요.",
      );
      return;
    }
    await setAudioModeAsync({ playsInSilentMode: true, allowsRecording: true });
    if (leavingRef.current) return;
    setSeconds(0);
    setSentCount(0);
    setTranscripts([]);
    setShowTranscript(false);
    setLastError("");
    setRiskScore(null);
    setAlertStage(undefined);
    lastRiskUtterance.current = 0;
    utteranceTexts.current.clear();
    const sessionId = newSessionId();
    sessionRef.current = sessionId;
    console.info("[voice] recording started");
    runningRef.current = true;
    loopActiveRef.current = true;
    setIsRecording(true);
    recordTaskRef.current = recordLoop(sessionId)
      .catch((e) => {
        if (sessionRef.current !== sessionId) return;
        console.warn("[voice] recording failed", e);
        setLastError(
          e instanceof Error ? e.message : "녹음을 시작하지 못했어요.",
        );
        runningRef.current = false;
        setIsRecording(false);
      })
      .finally(() => {
        loopActiveRef.current = false;
        recordTaskRef.current = null;
      });
  };

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.top}>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="뒤로가기"
          hitSlop={12}
          onPress={goBack}
        >
          <Glass kind="back">
            <BackIcon />
          </Glass>
        </Pressable>
        {isRecording ? (
          <Glass kind="pill" width={pillWidth}>
            <Text style={styles.pillText} numberOfLines={1}>
              {`Listening...  ${formatTime(seconds)}`}
            </Text>
          </Glass>
        ) : (
          <View style={{ width: pillWidth, height: 41 }} />
        )}
      </View>

      <View
        style={styles.center}
        onLayout={(e) =>
          setCenterSize({
            w: e.nativeEvent.layout.width,
            h: e.nativeEvent.layout.height,
          })
        }
      >
        <MicButton pulse={pulse} onPress={toggleRecording} scale={micScale} />
      </View>

      <View style={[styles.texts, compact && styles.textsCompact]}>
        {/* ① 위험도 */}
        <View
          pointerEvents="none"
          style={{ opacity: isRecording || riskScore != null ? 1 : 0 }}
        >
          <RiskSignal score={riskScore} stage={alertStage} width={Math.min(204, screenW - 32)} />
        </View>

        {/* ② 안내 */}
        <View style={styles.group}>
          <Text
            style={[styles.title, level === "danger" && styles.titleDanger]}
          >
            {level === "danger"
              ? "보이스피싱이 의심돼요"
              : isRecording
                ? "통화 녹음 중입니다."
                : "마이크를 눌러 시작하세요"}
          </Text>
          <Text style={styles.subtitle}>
            스피커폰을 켜고 휴대폰을 가까이 대주세요.
          </Text>
        </View>

        {/* ③ 전사 */}
        <View style={[styles.liveArea, compact && styles.liveAreaCompact]}>
          {lastError ? <Text style={styles.error}>{lastError}</Text> : null}
          {isRecording || transcript ? (
            <Text style={styles.live} numberOfLines={2}>
              {transcript || "음성을 기다리고 있어요…"}
            </Text>
          ) : null}
          {isRecording || sentCount > 0 || transcript ? (
            <Pressable
              accessibilityRole="button"
              onPress={() => setShowTranscript(true)}
              style={styles.transcriptButton}
            >
              <Text style={styles.transcriptButtonText}>전체 전사 보기</Text>
            </Pressable>
          ) : null}
        </View>
      </View>

      <Modal
        visible={showTranscript}
        animationType="slide"
        onRequestClose={() => setShowTranscript(false)}
      >
        <SafeAreaView style={styles.container}>
          <View style={styles.transcriptHeader}>
            <Text style={styles.title}>전체 전사</Text>
            <Pressable
              accessibilityRole="button"
              onPress={() => setShowTranscript(false)}
            >
              <Text style={styles.transcriptButtonText}>닫기</Text>
            </Pressable>
          </View>
          <ScrollView
            style={styles.transcriptScroll}
            contentContainerStyle={styles.transcriptContent}
          >
            <Text selectable style={styles.transcriptText}>
              {transcript ||
                "아직 인식된 문장이 없어요. 말을 마친 뒤 잠시 기다려 주세요."}
            </Text>
          </ScrollView>
          <Text style={styles.transcriptNote}>
            {isRecording
              ? "녹음 중 · 문장이 인식되면 추가돼요."
              : "녹음 종료 · 새 녹음을 시작하면 전사문이 초기화돼요."}
          </Text>
        </SafeAreaView>
      </Modal>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.bg },
  top: {
    zIndex: 10,
    elevation: 10,
    flexDirection: "row",
    alignItems: "center",
    gap: 19,
    paddingLeft: 33,
    marginTop: 20,
  },
  // 피그마 Listening: 검정 + #F56969 20% → #311515, 그림자 Y4 Blur4 25%
  pillText: {
    fontSize: 15,
    color: "#311515",
    paddingVertical: 8,
    paddingHorizontal: 6,
    textShadowColor: "rgba(0,0,0,0.25)",
    textShadowOffset: { width: 0, height: 4 },
    textShadowRadius: 4,
  },
  center: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    paddingTop: 30,
  },
  texts: { alignItems: "center", gap: 24, paddingBottom: 12 },
  textsCompact: { gap: 14, paddingBottom: 8 },
  group: { alignItems: "center", gap: 6 },
  liveArea: { minHeight: 90, alignItems: "center", gap: 2 },
  liveAreaCompact: { minHeight: 80, gap: 0 },
  title: { fontSize: 20, fontWeight: "600", color: COLORS.text },
  titleDanger: { color: COLORS.danger },
  subtitle: { fontSize: 14, color: "#A8A8A8" },
  live: {
    fontSize: 15,
    color: COLORS.text,
    textAlign: "center",
    paddingHorizontal: 40,
  },
  error: {
    fontSize: 12,
    color: "#B42318",
    textAlign: "center",
    paddingHorizontal: 24,
  },
  transcriptButton: { paddingHorizontal: 16, paddingVertical: 8 },
  transcriptButtonText: { fontSize: 15, color: COLORS.text, fontWeight: "600" },
  transcriptHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    padding: 24,
  },
  transcriptScroll: { flex: 1 },
  transcriptContent: { paddingHorizontal: 24, paddingBottom: 24 },
  transcriptText: { fontSize: 17, lineHeight: 28, color: COLORS.text },
  transcriptNote: { fontSize: 13, color: "#686868", padding: 24 },
  bottom: { paddingBottom: 22 },
});
