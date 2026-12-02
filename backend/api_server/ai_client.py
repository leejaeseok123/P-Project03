import logging
from typing import Any

import httpx
from pydantic import BaseModel, Field, ValidationError

from config import Settings
from database import Store
from schemas import RiskLevel

LOG = logging.getLogger(__name__)


class AIAnalysisResponse(BaseModel):
    id: str
    risk_level: RiskLevel
    score: float | None = Field(ge=0, le=1, allow_inf_nan=False)
    summary: str
    reasons: list[str]
    details: dict[str, Any]


def analyze_in_background(
    store: Store, settings: Settings, analysis_id: str,
    kind: str, payload: dict,
) -> None:
    """Run one URL/SMS analysis after the HTTP 202 response is sent."""
    store.update_analysis(analysis_id, "processing")
    try:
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
    except httpx.TimeoutException:
        error = "AI 서버 응답 시간이 초과되었습니다."
    except httpx.HTTPStatusError:
        error = "AI 서버가 분석 요청을 처리하지 못했습니다."
    except httpx.RequestError:
        error = "AI 서버에 연결할 수 없습니다."
    except (ValidationError, ValueError, TypeError):
        error = "AI 서버 응답 형식이 올바르지 않습니다."
    except Exception:
        LOG.exception("AI analysis failed for request %s", analysis_id)
        error = "AI 분석 중 오류가 발생했습니다."
    else:
        store.update_analysis(
            analysis_id, "completed", result.model_dump(exclude={"id"})
        )
        return
    store.update_analysis(analysis_id, "failed", error=error)
