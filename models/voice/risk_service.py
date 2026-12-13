"""Session adapter for the team's submitted model; no policy/weight changes."""
import hashlib
import time
from dataclasses import dataclass

from backend.services.voice import analyzer
from models.voice.text import split_sentences


@dataclass
class Call:
    model_call: object
    touched: float
    utterance: int = 0
    text_hash: str = ""
    result: dict | None = None
    complete: bool = True


class RiskSessions:
    def __init__(self, model_factory=analyzer.get_model, limit=128, idle_seconds=900):
        self.model_factory, self.limit, self.idle_seconds = model_factory, limit, idle_seconds
        self.calls = {}

    def warm(self):
        with analyzer._INFERENCE_LOCK:
            model = self.model_factory()
            model.new_call().push("안녕하세요.")
            self._clear_cache(model)

    @staticmethod
    def _clear_cache(model):
        encoder = getattr(model.baseline.base_model, "encoder", None)
        if encoder is not None:
            encoder.cache.clear()

    def close(self, session_id):
        with analyzer._INFERENCE_LOCK:
            self.calls.pop(session_id, None)

    def push(self, session_id, utterance_id, text):
        began = time.perf_counter()
        fingerprint = hashlib.sha256(text.encode()).hexdigest()
        with analyzer._INFERENCE_LOCK:
            now = time.monotonic()
            for key in [key for key, call in self.calls.items() if now - call.touched > self.idle_seconds]:
                self.calls.pop(key)
            call = self.calls.get(session_id)
            if call is not None and utterance_id <= call.utterance:
                if utterance_id == call.utterance and fingerprint == call.text_hash:
                    return call.result
                raise ValueError("Utterance is stale or has conflicting content")
            if call is None:
                if len(self.calls) >= self.limit:
                    raise RuntimeError("Too many active risk sessions")
                call = Call(self.model_factory().new_call(), now)
                self.calls[session_id] = call
            call.complete &= utterance_id == call.utterance + 1
            sentences, _ = split_sentences([(text, None)])
            if not sentences:
                raise ValueError("No sentence to classify")
            model = self.model_factory()
            try:
                traces = [call.model_call.push(sentence) for sentence in sentences]
            finally:
                self._clear_cache(model)
            final = traces[-1]
            call.utterance, call.text_hash, call.touched = utterance_id, fingerprint, now
            level = final["alert_level"]
            call.result = {
                "session_id": session_id, "utterance_id": utterance_id,
                "score": float(max(final["max_score"], final["learned_pooled_score"])),
                "alert_level": level, "alert_stage": final["alert_stage"], "alert_label": final["alert_label"],
                "risk_level": ("unknown", "medium", "high")[level], "model_version": final["model_version"],
                "analysis_status": "completed" if call.complete else "partial",
                "sentence_count": final.get("step"),
                "first_attention_step": final.get("first_attention_step"),
                "first_emergency_step": final.get("first_emergency_step"),
                "inference_ms": (time.perf_counter() - began) * 1000,
                "score_meaning": "uncalibrated score; use the model's alert_stage for UI",
            }
            return call.result
