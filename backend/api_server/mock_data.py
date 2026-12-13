from datetime import UTC, datetime
from uuid import UUID

from backend.api_server.schemas import AnalysisResult

MOCK_VOICE_ID = UUID("550e8400-e29b-41d4-a716-446655440002")
MOCK_SMS_ID = UUID("550e8400-e29b-41d4-a716-446655440000")
MOCK_URL_ID = UUID("550e8400-e29b-41d4-a716-446655440001")


def voice_result(is_phishing: bool) -> AnalysisResult:
    return AnalysisResult(
        id=MOCK_VOICE_ID,
        type="voice",
        status="completed",
        risk_level="high" if is_phishing else "low",
        score=0.92 if is_phishing else 0.08,
        summary="보이스피싱 의심"
        if is_phishing
        else "보이스피싱 징후가 발견되지 않았습니다.",
        reasons=["기관 사칭", "송금 요구"] if is_phishing else [],
        recommendation=(
            "송금을 중단하고 해당 기관에 직접 확인하세요."
            if is_phishing
            else "분석 결과는 참고용이며, 금전·개인정보 요구는 별도로 확인하세요."
        ),
        created_at=datetime(2026, 12, 1, 1, 0, 0, tzinfo=UTC),
        updated_at=datetime(2026, 12, 1, 1, 0, 3, tzinfo=UTC),
    )


def sms_result(is_phishing: bool) -> AnalysisResult:
    return AnalysisResult(
        id=MOCK_SMS_ID,
        type="sms",
        status="completed",
        risk_level="high" if is_phishing else "low",
        score=0.92 if is_phishing else 0.08,
        summary="스미싱 의심" if is_phishing else "스미싱 징후가 발견되지 않았습니다.",
        reasons=["택배·배송 사칭", "외부 링크 접속 유도"] if is_phishing else [],
        recommendation=(
            "문자 내 링크에 접속하지 말고 공식 배송 서비스를 통해 직접 확인하세요."
            if is_phishing
            else "분석 결과는 참고용이며, 링크 접속 전 발신자를 확인하세요."
        ),
        details={
            "urls": ["https://delivery-check.example/confirm"] if is_phishing else [],
            "suspicious_texts": ["주소 확인", "링크 접속"] if is_phishing else [],
        },
        created_at=datetime(2026, 12, 1, 1, 0, 0, tzinfo=UTC),
        updated_at=datetime(2026, 12, 1, 1, 0, 3, tzinfo=UTC),
    )


def url_result(is_phishing: bool) -> AnalysisResult:
    return AnalysisResult(
        id=MOCK_URL_ID,
        type="url",
        status="completed",
        risk_level="high" if is_phishing else "low",
        score=0.92 if is_phishing else 0.08,
        summary="피싱 URL 의심"
        if is_phishing
        else "피싱 URL 징후가 발견되지 않았습니다.",
        reasons=["배송 서비스 사칭", "개인정보 입력 유도"] if is_phishing else [],
        recommendation=(
            "해당 사이트에 개인정보를 입력하지 말고 공식 사이트로 직접 접속하세요."
            if is_phishing
            else "분석 결과는 참고용이며, 개인정보 입력 전 주소를 확인하세요."
        ),
        details={
            "domain": "delivery-check.example" if is_phishing else "example.com",
            "blacklisted": None,
            "suspicious_features": ["배송 서비스를 사칭한 도메인", "개인정보 입력 유도"]
            if is_phishing
            else [],
        },
        created_at=datetime(2026, 12, 1, 1, 0, 0, tzinfo=UTC),
        updated_at=datetime(2026, 12, 1, 1, 0, 3, tzinfo=UTC),
    )


def mock_result(analysis_id: UUID, is_phishing: bool) -> AnalysisResult | None:
    factory = {
        MOCK_VOICE_ID: voice_result,
        MOCK_SMS_ID: sms_result,
        MOCK_URL_ID: url_result,
    }.get(analysis_id)
    return factory(is_phishing) if factory else None
