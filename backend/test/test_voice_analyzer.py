import pytest

from backend.services.voice import analyzer


class FakeCall:
    def __init__(self, level):
        self.level, self.step = level, 0

    def push(self, sentence):
        self.step += 1
        return {"step": self.step, "alert_level": self.level,
                "alert_label": ("무경보", "주의", "비상")[self.level],
                "alert_stage": ("none", "caution", "emergency")[self.level],
                "model_version": "test", "max_score": .4,
                "learned_pooled_score": .3, "delta": None if self.step == 1 else 0.,
                "first_attention_step": 1 if self.level else None,
                "first_emergency_step": 1 if self.level == 2 else None}


@pytest.mark.parametrize("level,risk", [(0,"unknown"),(1,"medium"),(2,"high")])
def test_transcript_preserves_sentences_and_stages(monkeypatch, level, risk):
    class Model:
        def new_call(self):
            return FakeCall(level)
    monkeypatch.setattr(analyzer, "get_model", lambda: Model())
    result = analyzer.analyze_transcription({"segments": [
        {"text": "안녕하세요. 직접 확인하겠습니다.", "start": 0, "end": 3},
        {"text": "감사합니다.", "start": 3, "end": 5}], "model": "test"})
    assert result["risk_level"] == risk
    assert result["details"]["mock"] is False
    assert [r["step"] for r in result["details"]["sentence_results"]] == [1,2,3]
    assert [r["segment_end_seconds"] for r in result["details"]["sentence_results"]] == [3,3,5]
    assert result["details"]["first_emergency_step"] == (1 if level == 2 else None)
    if level == 0:
        assert "안전 판정이 아닙니다" in result["recommendation"]


def test_empty_transcription_fails():
    with pytest.raises(ValueError):
        analyzer.analyze_transcription({"segments": []})


def test_audio_failure_is_not_replaced_by_mock(tmp_path, monkeypatch):
    path = tmp_path/"bad.wav"
    path.write_bytes(b"invalid")
    def fail(_):
        raise ValueError("invalid audio")
    monkeypatch.setattr(analyzer,"transcribe",fail)
    with pytest.raises(ValueError,match="invalid audio"):
        analyzer.analyze_voice(path,"audio/wav")
