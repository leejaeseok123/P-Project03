import json
from pathlib import Path
import sys

import httpx
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "api_server"))

import ai_client
from config import Settings
from database import Store
from main import create_app


@pytest.fixture
def settings(tmp_path):
    return Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        upload_dir=tmp_path / "uploads",
        ai_server_url="http://127.0.0.1:8001",
        ai_timeout_seconds=2,
        mock_mode=None,
    )


def install_ai(monkeypatch, handler):
    def post(url, *, json, timeout, trust_env):
        assert timeout == 2
        assert trust_env is False
        return handler(httpx.Request("POST", url, json=json))

    monkeypatch.setattr(ai_client.httpx, "post", post)


def result_for(request):
    return {
        "id": json.loads(request.content)["id"],
        "risk_level": "medium",
        "score": 0.7,
        "summary": "주의가 필요함",
        "reasons": ["분석 근거"],
        "details": {"test": True},
    }


@pytest.mark.parametrize("kind,payload", [
    ("url", {"url": "https://example.com/"}),
    ("sms", {"text": "엄마 상품권 사서 보내줘"}),
])
def test_real_mode_calls_ai_and_persists_result(settings, monkeypatch, kind, payload):
    app = create_app(settings)
    calls = []

    def handler(request):
        calls.append(request)
        data = json.loads(request.content)
        assert data == {**payload, "id": data["id"]}
        assert request.url.path == f"/internal/{kind}"
        assert app.state.store.get(data["id"])["status"] == "processing"
        return httpx.Response(200, json=result_for(request), request=request)

    install_ai(monkeypatch, handler)
    with TestClient(app) as client:
        accepted = client.post(f"/api/{kind}", json=payload)
        assert accepted.status_code == 202
        assert accepted.json()["status"] == "pending"
        analysis_id = accepted.json()["id"]
        result = client.get(f"/api/result/{analysis_id}").json()
        assert result["id"] == analysis_id
        assert result["type"] == kind
        assert result["status"] == "completed"
        assert result["score"] == 0.7
        assert result["summary"] == "주의가 필요함"
        assert result["reasons"] == ["분석 근거"]
        assert result["error"] is None
        history = client.get("/api/history?status=completed").json()
        assert history["total"] == 1
        assert history["items"][0]["id"] == analysis_id
        assert "payload" not in result
    assert len(calls) == 1
    reopened = Store(settings.database_url)
    try:
        assert reopened.get(analysis_id)["status"] == "completed"
    finally:
        reopened.engine.dispose()


@pytest.mark.parametrize("failure", [
    "timeout", "connection", "http", "json", "score", "id", "fields", "unexpected",
])
def test_ai_failure_is_saved(settings, monkeypatch, failure):
    def handler(request):
        if failure == "timeout":
            raise httpx.ReadTimeout("private server URL", request=request)
        if failure == "connection":
            raise httpx.ConnectError("private server URL", request=request)
        if failure == "unexpected":
            raise RuntimeError("private diagnostic")
        if failure == "http":
            return httpx.Response(503, text="private diagnostic", request=request)
        if failure == "json":
            return httpx.Response(200, text="not json", request=request)
        result = result_for(request)
        if failure == "score":
            result["score"] = 7
        if failure == "id":
            result["id"] = "wrong-id"
        if failure == "fields":
            result.pop("risk_level")
        return httpx.Response(200, json=result, request=request)

    install_ai(monkeypatch, handler)
    with TestClient(create_app(settings)) as client:
        accepted = client.post("/api/sms", json={"text": "테스트"})
        assert accepted.status_code == 202
        result = client.get(f"/api/result/{accepted.json()['id']}").json()
        assert result["status"] == "failed"
        assert result["score"] is None
        assert result["risk_level"] is None
        assert result["error"]
        assert "private" not in result["error"]
        assert client.get("/api/history?status=failed").json()["total"] == 1


@pytest.mark.parametrize("mode", [True, False])
def test_mock_mode_skips_ai_and_storage(settings, monkeypatch, mode):
    settings.mock_mode = mode
    install_ai(monkeypatch, lambda request: pytest.fail("Mock mode called AI"))
    with TestClient(create_app(settings)) as client:
        for kind, payload in [("url", {"url": "https://example.com"}), ("sms", {"text": "테스트"})]:
            accepted = client.post(f"/api/{kind}", json=payload)
            result = client.get(f"/api/result/{accepted.json()['id']}").json()
            assert result["status"] == "completed"
            assert result["score"] == (0.92 if mode else 0.08)
        assert client.get("/api/history").json()["total"] == 0


def test_without_ai_url_keeps_pending(settings, monkeypatch):
    settings.ai_server_url = None
    install_ai(monkeypatch, lambda request: pytest.fail("Unconfigured AI called"))
    with TestClient(create_app(settings)) as client:
        accepted = client.post("/api/url", json={"url": "https://example.com"})
        result = client.get(f"/api/result/{accepted.json()['id']}").json()
        assert result["status"] == "pending"


def test_voice_is_not_sent_to_text_ai(settings, monkeypatch):
    install_ai(monkeypatch, lambda request: pytest.fail("Voice called text AI"))
    with TestClient(create_app(settings)) as client:
        accepted = client.post("/api/voice", files={"file": ("test.wav", b"test", "audio/wav")})
        assert accepted.status_code == 202
        result = client.get(f"/api/result/{accepted.json()['id']}").json()
        assert result["status"] == "pending"


def test_settings_read_env_file(tmp_path):
    env = tmp_path / ".env"
    env.write_text("AI_SERVER_URL=http://127.0.0.1:8001\nAI_TIMEOUT_SECONDS=12\n", encoding="utf-8")
    settings = Settings(_env_file=env)
    assert str(settings.ai_server_url).rstrip("/") == "http://127.0.0.1:8001"
    assert settings.ai_timeout_seconds == 12


@pytest.mark.parametrize("payload", [{}, {"text": " "}, {"text": "x" * 10001}])
def test_invalid_input_does_not_call_ai(settings, monkeypatch, payload):
    install_ai(monkeypatch, lambda request: pytest.fail("Invalid input called AI"))
    with TestClient(create_app(settings)) as client:
        assert client.post("/api/sms", json=payload).status_code == 422
        assert client.get("/api/history").json()["total"] == 0


@pytest.mark.parametrize("origin,allowed", [
    ("http://localhost:8081", True),
    ("https://untrusted.example", False),
])
def test_cors_only_allows_configured_origin(settings, origin, allowed):
    settings.cors_origins = ["http://localhost:8081"]
    with TestClient(create_app(settings)) as client:
        response = client.options("/api/url", headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        })
        assert response.status_code == (200 if allowed else 400)
        assert response.headers.get("access-control-allow-origin") == (origin if allowed else None)


def test_cors_is_not_enabled_by_default(settings):
    with TestClient(create_app(settings)) as client:
        response = client.get("/health", headers={"Origin": "http://localhost:8081"})
        assert response.status_code == 200
        assert "access-control-allow-origin" not in response.headers
