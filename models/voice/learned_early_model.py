"""Learned early signals on the shared frozen A.X encoder, plus baseline stages."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import joblib
import numpy as np

from models.voice.text import ROOT
from models.voice.final_model import FINAL_DIR, sha, sigmoid
from models.voice.staged_model import StagedVoiceModel, POLICY_PATH as BASE_POLICY, STAGES

DIRECTORY = ROOT / "models/voice/artifacts/submission_v1/learned"


class LearnedEarlyVoiceModel:
    def __init__(self, directory=DIRECTORY, mode="attention", device=None,
                 base_directory=FINAL_DIR, base_policy_path=BASE_POLICY):
        if mode not in ("attention", "dual"):
            raise ValueError("mode must be attention or dual")
        folder = Path(directory) / ("model" if mode == "attention" else "model_dual")
        self.policy = json.loads((folder / "policy.json").read_text())
        if sha(folder / "head.joblib") != self.policy["head_sha256"]:
            raise ValueError("Learned head integrity check failed")
        base_directory = Path(base_directory)
        if sha(base_directory / "model.joblib") != self.policy["baseline_model_sha256"] or sha(Path(base_policy_path)) != self.policy["baseline_policy_sha256"]:
            raise ValueError("Learned policy belongs to a different baseline")
        self.artifact = joblib.load(folder / "head.joblib")
        self.head = self.artifact["head"]
        if self.artifact["format_version"] != 1:
            raise ValueError("Unsupported learned-head format")
        for name in ("caution_threshold", "emergency_threshold"):
            value = self.policy[name]
            if not isinstance(value, (float, int)) or not math.isfinite(value) or not 0 <= value <= 2:
                raise ValueError("Invalid threshold")
        self.baseline = StagedVoiceModel(directory=base_directory, policy_path=base_policy_path, device=device)
        if self.artifact["encoder"] != self.baseline.base_model.bundle["encoder"]:
            raise ValueError("Encoder identity differs from the learned training features")

    def new_call(self):
        return LearnedEarlyCall(self)


class LearnedEarlyCall:
    def __init__(self, model):
        self.model, self.baseline = model, model.baseline.new_call()
        self.top = []
        self.level, self.first_attention, self.first_emergency = 0, None, None

    def push(self, sentence):
        baseline = self.baseline.push(sentence)
        head, policy = self.model.head, self.model.policy
        raw, pooled = 0., 0.
        if head is not None:
            # FrozenAX caches the exact window already encoded by baseline.push:
            # this reuses that vector rather than a second transformer forward.
            vector = self.model.baseline.base_model.encode([baseline["window_text"]])[0]
            logit = np.float32(vector @ head["coef"] + head["bias"])
            self.top.append(float(logit)); self.top.sort(reverse=True)
            del self.top[head["k"]:]
            raw, pooled = sigmoid(logit), sigmoid(np.mean(self.top, dtype=np.float32))
        learned = (2 if pooled >= policy["emergency_threshold"] else 1 if raw >= policy["caution_threshold"] else 0) if head is not None else 0
        self.level = max(self.level, baseline["alert_level"], learned)
        baseline_signal = next(i for i, entry in enumerate(STAGES) if entry[0] == baseline["current_signal_stage"])
        current_signal = max(baseline_signal, learned)
        step = baseline["step"]
        if self.level >= 1 and self.first_attention is None:
            self.first_attention = step
        if self.level == 2 and self.first_emergency is None:
            self.first_emergency = step
        return {**baseline, "ax_model_version": baseline["model_version"], "model_version": policy["model_version"],
                "baseline_alert_label": baseline["alert_label"],
                "baseline_first_attention_step": baseline["first_attention_step"],
                "baseline_first_emergency_step": baseline["first_emergency_step"],
                "learned_window_score": raw, "learned_pooled_score": pooled,
                "learned_caution_threshold": policy["caution_threshold"], "learned_emergency_threshold": policy["emergency_threshold"],
                "alert_level": self.level, "alert_stage": STAGES[self.level][0], "alert_label": STAGES[self.level][1],
                "current_signal_stage": STAGES[current_signal][0], "stage_held": self.level > current_signal,
                "first_attention_step": self.first_attention, "first_emergency_step": self.first_emergency,
                "alert": self.level == 2, "ever_alert": self.level == 2,
                "risk_level": "high" if self.level == 2 else "unknown",
                "stage_policy_version": policy["model_version"]}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--text-file", required=True, type=Path)
    p.add_argument("--mode", choices=("attention", "dual"), default="attention")
    p.add_argument("--device", choices=("cpu", "mps", "cuda"))
    args = p.parse_args()
    from models.voice.text import split_sentences
    call = LearnedEarlyVoiceModel(mode=args.mode, device=args.device).new_call()
    for sentence in split_sentences([(args.text_file.read_text(encoding="utf-8"), None)])[0]:
        print(json.dumps({"sentence": sentence, **call.push(sentence)}, ensure_ascii=False), flush=True)
