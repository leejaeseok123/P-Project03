"""Fixed voice model v1: frozen A.X, linear head, causal top-3, greeting loss."""
from __future__ import annotations

from collections import deque
import hashlib
import json
from pathlib import Path

import joblib
import numpy as np

from models.voice.text import ROOT

FINAL_DIR = ROOT / "models/voice/artifacts/submission_v1/base"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sigmoid(value):
    return float(np.float32(1.) / (np.float32(1.)+np.exp(-np.clip(np.float32(value), -80, 80))))


class VoiceModel:
    """Share one lazy encoder across independent call sessions."""
    def __init__(self, directory=FINAL_DIR, encoder=None, device=None):
        directory = Path(directory)
        manifest = json.loads((directory / "manifest.json").read_text())
        if sha(directory / "model.joblib") != manifest["model_sha256"]:
            raise ValueError("Final model integrity check failed")
        self.bundle = joblib.load(directory / "model.joblib")
        if self.bundle["format_version"] != 1:
            raise ValueError("Unsupported final model format")
        self.encoder, self.device = encoder, device

    def encode(self, texts):
        if self.encoder is None:
            import torch
            from models.voice.encoder import FrozenAX
            device = self.device or ("cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu")
            identity = self.bundle["encoder"]
            self.encoder = FrozenAX(identity["model"], identity["revision"], device, batch_size=1)
        vectors = np.asarray(self.encoder.encode(texts), dtype=np.float32)
        if vectors.shape != (len(texts), len(self.bundle["coef"])) or not np.isfinite(vectors).all():
            raise ValueError("Invalid encoder features")
        return vectors

    def new_call(self):
        return VoiceCall(self)


class VoiceCall:
    def __init__(self, model):
        self.model = model
        self.sentences = deque(maxlen=model.bundle["window_sentences"])
        self.top = []
        self.step, self.previous_score, self.peak_score, self.alerted = 0, None, 0., False

    def push(self, sentence):
        if not isinstance(sentence, str) or not sentence.strip():
            raise ValueError("Provide one non-empty complete sentence")
        sentence = sentence.strip()
        pending = [*self.sentences, sentence][-self.model.bundle["window_sentences"]:]
        text = " ".join(pending)
        vector = self.model.encode([text])[0]
        logit = np.float32(vector @ self.model.bundle["coef"] + self.model.bundle["bias"])
        self.sentences.append(sentence)
        self.step += 1
        self.top.append((logit, self.step))
        self.top.sort(key=lambda item: (-float(item[0]), item[1]))
        del self.top[self.model.bundle["pool_k"]:]
        pooled = np.mean([item[0] for item in self.top], dtype=np.float32)
        score = sigmoid(pooled)
        threshold = self.model.bundle["threshold"]
        self.peak_score = max(self.peak_score, score)
        self.alerted = self.alerted or score >= threshold
        result = {"model_version": self.model.bundle["model_version"], "step": self.step,
                  "window_text": text, "window_score": sigmoid(logit), "score": score,
                  "delta": score-self.previous_score if self.previous_score is not None else None,
                  "max_score": self.peak_score, "threshold": threshold,
                  "alert": score >= threshold, "ever_alert": self.alerted,
                  "risk_level": "high" if self.alerted else "unknown",
                  "evidence_steps": [item[1] for item in self.top]}
        self.previous_score = score
        return result
