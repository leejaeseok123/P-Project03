from types import SimpleNamespace
import unittest

from llm.voice.risk_service import RiskSessions


class FakeCall:
    def __init__(self):
        self.step = 0
        self.level = 0

    def push(self, text):
        self.step += 1
        self.level = max(self.level, 2 if "인증번호" in text else 1 if "송금" in text else 0)
        return {"alert_level": self.level, "alert_stage": ("none", "caution", "emergency")[self.level],
                "alert_label": ("무경보", "주의", "비상")[self.level], "max_score": 0.1,
                "learned_pooled_score": 0.1, "model_version": "test-model"}


class RiskSessionTests(unittest.TestCase):
    def setUp(self):
        model = SimpleNamespace(new_call=FakeCall, baseline=SimpleNamespace(base_model=SimpleNamespace(encoder=None)))
        self.service = RiskSessions(lambda: model)

    def test_calls_are_isolated_and_model_stage_is_authoritative(self):
        self.assertEqual(self.service.push("a", 1, "인증번호를 알려 주세요.")["alert_stage"], "emergency")
        self.assertEqual(self.service.push("a", 2, "안녕하세요.")["alert_stage"], "emergency")
        self.assertEqual(self.service.push("b", 1, "안녕하세요.")["alert_stage"], "none")

    def test_retry_is_idempotent_and_conflicting_replay_is_rejected(self):
        first = self.service.push("a", 1, "안녕하세요.")
        self.assertIs(self.service.push("a", 1, "안녕하세요."), first)
        self.assertEqual(self.service.calls["a"].model_call.step, 1)
        with self.assertRaises(ValueError):
            self.service.push("a", 1, "다른 내용.")

    def test_missing_context_is_marked_and_closing_resets_state(self):
        self.assertEqual(self.service.push("a", 2, "송금해 주세요.")["analysis_status"], "partial")
        self.service.close("a")
        result = self.service.push("a", 1, "안녕하세요.")
        self.assertEqual(result["analysis_status"], "completed")
        self.assertEqual(result["alert_stage"], "none")


if __name__ == "__main__":
    unittest.main()
