import logging
import os
from pathlib import Path
from typing import Any

import httpx
from pydantic import BaseModel, Field

from backend.api_server.config import Settings
from backend.api_server.database import Store
from backend.api_server.schemas import RiskLevel
from backend.services.voice import analyzer as voice_analyzer

LOG = logging.getLogger(__name__)


class ModelAnalysisResponse(BaseModel):
    risk_level: RiskLevel
    score: float | None = Field(ge=0, le=1, allow_inf_nan=False)
    summary: str
    reasons: list[str]
    details: dict[str, Any]
    recommendation: str | None = None


class AIAnalysisResponse(ModelAnalysisResponse):
    id: str


def analyze_in_background(
    store: Store,
    settings: Settings,
    analysis_id: str,
    kind: str,
    payload: dict,
) -> None:

    store.update_analysis(analysis_id, "processing")

    try:
        if kind == "voice":
            remote_voice = os.environ.get("VOICE_ANALYSIS_URL")
            if remote_voice:
                with Path(payload["path"]).open("rb") as audio:
                    response = httpx.post(remote_voice, data={"id": analysis_id},
                                          files={"file": (Path(payload["path"]).name, audio, payload["content_type"])},
                                          timeout=900, trust_env=False)
                response.raise_for_status()
                incoming = AIAnalysisResponse.model_validate(response.json())
                if incoming.id != analysis_id:
                    raise ValueError("Voice AI response ID does not match request")
                result = ModelAnalysisResponse.model_validate(incoming.model_dump(exclude={"id"}))
            else:
                result = ModelAnalysisResponse.model_validate(
                    voice_analyzer.analyze_voice(Path(payload["path"]), payload["content_type"])
                )

        else:
            if kind not in {"url", "sms"} or settings.ai_server_url is None:
                raise ValueError("Unsupported or unconfigured AI analysis")

            endpoint = f"{str(settings.ai_server_url).rstrip('/')}/internal/{kind}"

            response = httpx.post(
                endpoint,
                json={**payload, "id": analysis_id},
                timeout=settings.ai_timeout_seconds,
                trust_env=False,
            )

            response.raise_for_status()
            result = AIAnalysisResponse.model_validate(response.json())

            if result.id != analysis_id:
                raise ValueError("AI response ID does not match the request")

        store.update_analysis(
            analysis_id,
            "completed",
            result.model_dump(exclude={"id"}),
        )

    except Exception:
        LOG.exception("AI analysis failed: %s", analysis_id)

        store.update_analysis(
            analysis_id,
            "failed",
            error="AI 분석 중 오류가 발생했습니다.",
        )
