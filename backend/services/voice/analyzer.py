"""Uploaded audio -> local STT -> fixed A.X scores; API owns storage."""
from functools import lru_cache
import json
import os
from pathlib import Path
import subprocess
import sys
from threading import Lock
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
ARTIFACTS = ROOT / "models/voice/artifacts/submission_v1"
_INFERENCE_LOCK = Lock()


def transcribe(file_path: Path) -> dict:
    local = ROOT / ".venv-stt" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    interpreter = os.getenv("VOICE_STT_PYTHON") or (str(local) if local.is_file() else sys.executable)
    result = subprocess.run(
        [interpreter, "-m", "backend.services.voice.stt_worker", str(file_path.resolve())],
        cwd=ROOT, capture_output=True, text=True,
        timeout=float(os.getenv("VOICE_STT_TIMEOUT_SECONDS", "900")),
    )
    if result.returncode:
        # Server logs retain the diagnostic; API stores a generic failed result.
        raise RuntimeError(f"STT process failed ({result.returncode}): {result.stderr[-2000:]}")
    data = json.loads(result.stdout)
    if not data.get("segments"):
        raise ValueError("No speech was transcribed")
    return data


@lru_cache(maxsize=1)
def get_model():
    from models.voice.learned_early_model import LearnedEarlyVoiceModel
    return LearnedEarlyVoiceModel(
        directory=ARTIFACTS / "learned", mode="dual",
        base_directory=ARTIFACTS / "base", base_policy_path=ARTIFACTS / "stage_policy.json",
        device=os.getenv("VOICE_MODEL_DEVICE") or None,
    )


def analyze_transcription(transcription: dict) -> dict[str, Any]:
    from models.voice.text import split_sentences

    segments = transcription["segments"]
    sentences, times = split_sentences([(r["text"], r["end"]) for r in segments])
    if not sentences:
        raise ValueError("No text to classify")
    call = get_model().new_call()
    traces = []
    for sentence, end in zip(sentences, times):
        traces.append({"sentence": sentence, "segment_end_seconds": end, **call.push(sentence)})
    final = traces[-1]
    level = final["alert_level"]
    reasons = [f"{r['step']}번째 문장: {r['alert_label']}" for r in traces
               if r["alert_level"] and (r["step"] == 1 or r["alert_level"] > traces[r["step"]-2]["alert_level"])]
    return {
        "risk_level": ("unknown", "medium", "high")[level],
        "score": max(max(r["max_score"], r["learned_pooled_score"]) for r in traces),
        "summary": ("현재까지 뚜렷한 위험 근거가 감지되지 않았습니다.", "보이스피싱 주의가 필요합니다.", "보이스피싱 위험 신호가 감지됐습니다.")[level],
        "reasons": reasons,
        "recommendation": "송금·인증정보 전달을 멈추고 공식 연락처로 직접 확인하세요." if level else "무경보는 안전 판정이 아닙니다. 의심스러운 요구는 공식 연락처로 확인하세요.",
        "details": {
            "mock": False, "model_version": final["model_version"],
            "alert_stage": final["alert_stage"], "alert_label": final["alert_label"],
            "first_attention_step": final["first_attention_step"],
            "first_emergency_step": final["first_emergency_step"],
            "transcript": " ".join(r["text"] for r in segments),
            "segments": segments, "sentence_results": traces,
            "stt_model": transcription.get("model"), "stt_engine": transcription.get("engine"),
            "duration_seconds": transcription.get("duration_seconds"),
            "score_meaning": "uncalibrated classifier score; rules may escalate the stage independently",
            "processing_mode": "recorded audio; sequential sentence replay, not live interception",
        },
    }


def analyze_voice(file_path: Path, content_type: str) -> dict[str, Any]:
    if content_type not in {"audio/wav", "audio/mpeg", "audio/mp4"}:
        raise ValueError("Unsupported audio content type")
    if not file_path.is_file():
        raise FileNotFoundError(file_path)
    with _INFERENCE_LOCK:
        try:
            return analyze_transcription(transcribe(file_path))
        finally:
            # FrozenAX caches recent windows for the two heads to share a
            # forward pass; retaining all previous transcripts is unnecessary.
            if get_model.cache_info().currsize:
                encoder = get_model().baseline.base_model.encoder
                if encoder is not None:
                    encoder.cache.clear()


class LiveVoiceAnalysis:
    """One classifier call per live session; only newly finalized ASR text is pushed."""

    def __init__(self):
        self.call = None
        self.texts = []
        self.revision = 0
        self.steps = 0
        self.max_score = 0.

    def push(self, text: str) -> dict[str, Any]:
        from models.voice.text import split_sentences

        sentences, _ = split_sentences([(text, 0)])
        if not sentences:
            raise ValueError("No text to classify")
        # Uploaded and live inference share the encoder, whose cache is mutable.
        with _INFERENCE_LOCK:
            model = get_model()
            if self.call is None:
                self.call = model.new_call()
            try:
                for sentence in sentences:
                    final = self.call.push(sentence)
                    self.max_score = max(self.max_score, final["max_score"], final["learned_pooled_score"])
                    self.steps += 1
            finally:
                encoder = model.baseline.base_model.encoder
                if encoder is not None:
                    encoder.cache.clear()
        self.texts.append(text)
        self.revision += 1
        level = final["alert_level"]
        return {
            "revision": self.revision,
            "transcript": " ".join(self.texts),
            "risk_level": ("unknown", "medium", "high")[level],
            "score": self.max_score,
            "alert_stage": final["alert_stage"],
            "alert_label": final["alert_label"],
            "sentence_count": self.steps,
            "model_version": final["model_version"],
            "first_attention_step": final["first_attention_step"],
            "first_emergency_step": final["first_emergency_step"],
            "recommendation": "송금·인증정보 전달을 멈추고 공식 연락처로 직접 확인하세요." if level else "무경보는 안전 판정이 아닙니다. 의심스러운 요구는 공식 연락처로 확인하세요.",
        }
