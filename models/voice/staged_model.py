"""Three alert stages using independent early actions plus the fixed A.X model."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from models.voice.text import ROOT
from models.voice.final_model import FINAL_DIR, VoiceModel, sha
from models.voice.early_actions import EarlyActionState, VERSION as EARLY_ACTION_VERSION

POLICY_PATH = ROOT / "models/voice/artifacts/submission_v1/stage_policy.json"
STAGES = (("none", "무경보"), ("caution", "주의"), ("emergency", "비상"))


def finite_score(value):
    return not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value) and 0 <= value <= 1


class StageState:
    """Stages only escalate during a call; a new call gets a new state."""
    def __init__(self, caution_threshold, emergency_threshold):
        if not finite_score(caution_threshold) or not finite_score(emergency_threshold):
            raise ValueError("Thresholds must be finite scores in [0,1]")
        # The two thresholds act on DIFFERENT scores; their numeric order is not constrained.
        self.caution_threshold, self.emergency_threshold = caution_threshold, emergency_threshold
        self.step, self.level = 0, 0
        self.first_attention_step = self.first_emergency_step = None

    def update(self, window_score, pooled_score, step, early_level=0):
        if not finite_score(window_score) or not finite_score(pooled_score):
            raise ValueError("Invalid model score")
        if isinstance(step, bool) or not isinstance(step, int) or step != self.step+1:
            raise ValueError("Steps must be consecutive, starting at one")
        if isinstance(early_level, bool) or not isinstance(early_level, int) or early_level not in (0, 1, 2):
            raise ValueError("Invalid early-action level")
        ax_signal = 2 if pooled_score >= self.emergency_threshold else 1 if window_score >= self.caution_threshold else 0
        signal = max(ax_signal, early_level)
        self.level = max(self.level, signal)
        self.step = step
        if self.level >= 1 and self.first_attention_step is None:
            self.first_attention_step = step
        if self.level == 2 and self.first_emergency_step is None:
            self.first_emergency_step = step
        return {"alert_level": self.level, "alert_stage": STAGES[self.level][0], "alert_label": STAGES[self.level][1],
                "current_signal_stage": STAGES[signal][0], "stage_held": self.level > signal,
                "ax_signal_stage": STAGES[ax_signal][0],
                "caution_score": window_score, "emergency_score": pooled_score,
                "caution_threshold": self.caution_threshold, "emergency_threshold": self.emergency_threshold,
                "first_attention_step": self.first_attention_step, "first_emergency_step": self.first_emergency_step,
                "no_alarm_meaning": "no alert observed yet; never a safety guarantee"}


class StagedCall:
    def __init__(self, base_call, caution_threshold, early_actions_enabled=True):
        self.base_call = base_call
        self.state = StageState(caution_threshold, base_call.model.bundle["threshold"])
        self.early_actions = EarlyActionState() if early_actions_enabled else None

    def push(self, sentence):
        result = self.base_call.push(sentence)
        early = self.early_actions.observe(sentence, result["step"]) if self.early_actions else {
            "early_action_level": 0, "early_action_events": [], "early_action_evidence": []}
        stage = self.state.update(result["window_score"], result["score"], result["step"], early["early_action_level"])
        return {**result, "ax_alert": result["alert"], "ax_ever_alert": result["ever_alert"],
                "ax_risk_level": result["risk_level"], **stage, **early,
                "alert": stage["alert_level"] == 2, "ever_alert": stage["alert_level"] == 2,
                "risk_level": "high" if stage["alert_level"] == 2 else "unknown",
                "stage_policy_version": "three-stage-early-actions-v1" if self.early_actions else "three-stage-v1"}


class StagedVoiceModel:
    """Load one unchanged encoder/head and share it across isolated call sessions."""
    def __init__(self, directory=FINAL_DIR, policy_path=POLICY_PATH, encoder=None, device=None):
        self.policy = json.loads(Path(policy_path).read_text())
        if self.policy["model_sha256"] != sha(Path(directory) / "model.joblib"):
            raise ValueError("Stage policy belongs to a different A.X model")
        self.base_model = VoiceModel(directory, encoder=encoder, device=device)
        if self.policy["emergency_threshold"] != self.base_model.bundle["threshold"]:
            raise ValueError("Emergency threshold must preserve the fixed model policy")
        if self.policy.get("early_actions_enabled"):
            from models.voice import early_actions
            if self.policy["early_action_version"] != EARLY_ACTION_VERSION or self.policy["rules_sha256"] != sha(Path(early_actions.__file__)):
                raise ValueError("Early-action rules changed after policy freeze")
        StageState(self.policy["caution_threshold"], self.policy["emergency_threshold"])

    def new_call(self):
        return StagedCall(self.base_model.new_call(), self.policy["caution_threshold"], self.policy.get("early_actions_enabled", False))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--text-file", type=Path, required=True)
    p.add_argument("--policy", type=Path, default=POLICY_PATH)
    p.add_argument("--device", choices=("cpu", "mps", "cuda"))
    args = p.parse_args()
    from models.voice.text import split_sentences
    call = StagedVoiceModel(policy_path=args.policy, device=args.device).new_call()
    for sentence in split_sentences([(args.text_file.read_text(encoding="utf-8"), None)])[0]:
        print(json.dumps({"input_sentence": sentence, **call.push(sentence)}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
