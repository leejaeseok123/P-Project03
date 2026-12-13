import os

from pydantic import BaseModel, ConfigDict, Field, model_validator


class VoiceSettings(BaseModel):
    model_config = ConfigDict(frozen=True, allow_inf_nan=False, extra="forbid")

    silence_ms: int = Field(default=700, ge=20, le=5000)
    pre_roll_ms: int = Field(default=200, ge=0, le=1000)
    max_utterance_ms: int = Field(default=15000, ge=100, le=30000)
    rms_threshold: float = Field(default=0.015, gt=0, lt=1)
    max_packet_bytes: int = Field(default=64000, ge=640, le=320000)
    max_session_seconds: int = Field(default=1800, ge=1, le=7200)
    max_sessions: int = Field(default=4, ge=1, le=16)
    queue_size: int = Field(default=2, ge=1, le=8)
    start_timeout: float = Field(default=10, gt=0)
    idle_timeout: float = Field(default=30, gt=0)
    model_load_timeout: float = Field(default=180, gt=0)
    inference_wait_timeout: float = Field(default=30, gt=0)
    drain_timeout: float = Field(default=120, gt=0)

    @model_validator(mode="after")
    def validate_buffer_limits(self):
        if self.pre_roll_ms >= self.max_utterance_ms:
            raise ValueError("pre_roll_ms must be shorter than max_utterance_ms")
        return self

    @classmethod
    def from_env(cls):
        return cls(**{
            name: os.environ[f"VOICE_{name.upper()}"]
            for name in cls.model_fields
            if f"VOICE_{name.upper()}" in os.environ
        })
