"""실시간 음성 조각 입구: POST /api/voice/chunk  (작성: 김도원)

앱이 녹음하면서 약 1초마다 보내는 파일을 받아, 재석 음성 서버(WebSocket)로 이어서 보낸다.

    앱 ──(1초 파일)──▶ /api/voice/chunk
                         ① 통화(session_id)마다 음성 서버와 WebSocket 연결을 하나 열어 둠
                         ② 파일 → PCM(16kHz, mono, 16bit) 변환
                            - iPhone WAV: 헤더만 떼면 됨 (표준 라이브러리 wave)
                            - Android m4a: PyAV(av)로 디코딩
                         ③ 0.2초(6400바이트)씩 잘라서 음성 서버로 전송
                         ④ 그사이 도착한 전사 문장을 {"text": ...} 로 돌려줌
                         ⑤ is_last=true 이면 stop 을 보내고 남은 문장까지 받은 뒤 연결 종료

음성 서버 규칙: models/voice_stt/README.md 의 "WebSocket protocol v1" (feature/voice-api)
음성 서버 주소: 환경변수 VOICE_WS_URL (없으면 AI_SERVER_URL 의 http→ws + /internal/voice/stream)
앱 쪽 규칙: frontend/mobile/src/api/voiceChunk.ts 맨 위 주석
"""

import asyncio
import io
import json
import logging
import os
import time
import wave
import uuid
from dataclasses import dataclass, field

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from backend.services.voice.analyzer import LiveVoiceAnalysis

LOG = logging.getLogger(__name__)

router = APIRouter(prefix="/api/voice", tags=["voice"])

SAMPLE_RATE = 16000
PACKET_BYTES = 6400  # 0.2초 분량 (16000 * 2바이트 * 0.2)
READY_TIMEOUT = 200  # 첫 연결 때 모델 로딩 대기 (음성 서버 MODEL_LOAD_TIMEOUT=180)
FINISH_TIMEOUT = 60  # stop 후 남은 문장 대기
IDLE_CLOSE_SECONDS = 60  # 이 시간 동안 조각이 안 오면 연결 정리
RESULT_WAIT_SECONDS = 1.2  # 업로드를 막지 않고 완성된 전사/판정 응답을 기다림


@dataclass
class Relay:
    """통화 1번(session_id)에 대한 음성 서버 연결 상태."""

    ws: object
    risk_url: str | None = None
    risk_client: object | None = None  # app lifespan owns this reusable client
    risk_session_id: str = field(default_factory=lambda: "risk-" + uuid.uuid4().hex)
    risk: dict | None = None
    risk_error: str | None = None
    classifier: LiveVoiceAnalysis = field(default_factory=LiveVoiceAnalysis)
    analysis: dict | None = None
    transcript_texts: list[str] = field(default_factory=list)
    utterance_index: int = 0
    text_events: list[dict] = field(default_factory=list)
    texts: list[str] = field(default_factory=list)  # 아직 앱에 안 돌려준 문장
    error: str | None = None
    finished: asyncio.Event = field(default_factory=asyncio.Event)
    updated: asyncio.Event = field(default_factory=asyncio.Event)
    pending: dict[int, bytes] = field(default_factory=dict)  # 순서가 뒤바뀌어 도착한 조각
    next_index: int = 0
    last_index: int | None = None
    last_used: float = field(default_factory=time.monotonic)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    reader: asyncio.Task | None = None


_relays: dict[str, Relay] = {}
_opening: dict[str, asyncio.Task] = {}


def voice_ws_url(settings) -> str | None:
    url = os.environ.get("VOICE_WS_URL")
    if url:
        return url
    if settings.ai_server_url is None:
        return None
    base = str(settings.ai_server_url).rstrip("/")
    return base.replace("https://", "wss://", 1).replace("http://", "ws://", 1) + "/internal/voice/stream"


# ---------- ② 파일 → PCM ----------

def to_pcm(data: bytes) -> bytes:
    if data[:4] == b"RIFF":
        try:
            with wave.open(io.BytesIO(data)) as w:
                if (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, SAMPLE_RATE):
                    return w.readframes(w.getnframes())
        except wave.Error:
            pass  # 표준 형식이 아니면 아래 av 로 처리
    return decode_with_av(data)


def decode_with_av(data: bytes) -> bytes:
    try:
        import av
    except ImportError:
        raise HTTPException(415, "m4a 변환에 필요한 av 패키지가 설치되어 있지 않습니다.")
    out = bytearray()
    try:
        with av.open(io.BytesIO(data)) as container:
            resampler = av.AudioResampler(format="s16", layout="mono", rate=SAMPLE_RATE)
            for frame in container.decode(audio=0):
                for f in resampler.resample(frame):
                    out += bytes(f.planes[0])[: f.samples * 2]
            for f in resampler.resample(None):
                out += bytes(f.planes[0])[: f.samples * 2]
    except av.error.FFmpegError:
        raise HTTPException(415, "녹음 파일을 읽을 수 없습니다.")
    return bytes(out)


# ---------- ① 음성 서버 연결 ----------

async def read_loop(relay: Relay):
    """음성 서버가 보내는 메시지를 계속 받아 문장을 모아 둔다."""
    try:
        async for message in relay.ws:
            if not isinstance(message, str):
                continue
            event = json.loads(message)
            kind = event.get("type")
            if kind == "transcript" and event.get("text"):
                relay.transcript_texts.append(event["text"])
                relay.texts.append(event["text"])
                relay.utterance_index += 1
                utterance_id = event.get("utterance_id") or relay.utterance_index
                relay.text_events.append({"utterance_id": utterance_id, "text": event["text"],
                    "end_reason": event.get("end_reason"), "metrics": event.get("metrics", {}),
                    "received_at": time.monotonic()})
                relay.updated.set()
                if relay.risk_url:
                    try:
                        if relay.risk_client is None:
                            raise RuntimeError("Voice risk HTTP client was not initialized")
                        response = await relay.risk_client.post(relay.risk_url,
                            json={"session_id": relay.risk_session_id,
                                  "utterance_id": utterance_id, "text": event["text"]})
                        response.raise_for_status()
                        relay.risk = response.json()
                        level = relay.risk["alert_level"]
                        relay.analysis = {
                            "revision": utterance_id, "transcript": " ".join(relay.transcript_texts),
                            **{key: relay.risk[key] for key in
                               ("risk_level", "score", "alert_stage", "alert_label", "model_version")},
                            **{key: relay.risk.get(key) for key in
                               ("sentence_count", "first_attention_step", "first_emergency_step")},
                            "recommendation": "송금·인증정보 전달을 멈추고 공식 연락처로 직접 확인하세요."
                                if level else "무경보는 안전 판정이 아닙니다. 의심스러운 요구는 공식 연락처로 확인하세요.",
                        }
                        relay.risk_error = None
                    except Exception:
                        LOG.exception("voice risk classification failed")
                        relay.risk_error = "위험도 분석 서버 연결을 확인해 주세요."
                    finally:
                        relay.updated.set()
                else:
                    # Preserve develop's local A.X path when no GPU risk URL is set.
                    relay.analysis = await asyncio.to_thread(relay.classifier.push, event["text"])
                    relay.risk = {**relay.analysis, "utterance_id": utterance_id,
                                  "alert_level": {"none": 0, "caution": 1, "emergency": 2}[relay.analysis["alert_stage"]],
                                  "analysis_status": "completed"}
                    relay.updated.set()
            elif kind == "error":
                relay.error = event.get("message") or event.get("code") or "음성 서버 오류"
            elif kind == "finished":
                return
        if relay.error is None:
            relay.error = "음성 서버가 완료 메시지 없이 연결을 종료했습니다."
    except Exception as exc:  # 연결 끊김 등
        if relay.error is None and not relay.finished.is_set():
            LOG.exception("Live voice processing failed")
            relay.error = "실시간 음성 인식 또는 위험 분석에 실패했습니다."
    finally:
        relay.finished.set()
        relay.updated.set()


async def open_relay(session_id: str, url: str, risk_client=None) -> Relay:
    import websockets

    # The GPU endpoint is reached through the explicit SSH tunnel. Automatic
    # Windows proxy discovery can block the event loop before the handshake.
    ws = await websockets.connect(url, proxy=None, open_timeout=10, max_size=2**20)
    try:
        await ws.send(json.dumps({
            "type": "start",
            "session_id": session_id,
            "encoding": "pcm_s16le",
            "sample_rate": SAMPLE_RATE,
            "channels": 1,
        }))
        first = json.loads(await asyncio.wait_for(ws.recv(), READY_TIMEOUT))
        if first.get("type") != "ready":
            raise RuntimeError(first.get("message") or "음성 서버가 준비되지 않았습니다.")
    except Exception:
        await ws.close()
        raise
    relay = Relay(ws=ws, risk_url=os.environ.get("VOICE_RISK_URL"), risk_client=risk_client)
    relay.reader = asyncio.create_task(read_loop(relay))
    return relay


async def get_relay(session_id: str, url: str, risk_client=None) -> Relay:
    if session_id in _relays:
        return _relays[session_id]
    task = _opening.get(session_id)
    if task is None:  # 첫 조각이 연결을 여는 동안 다음 조각은 같은 연결을 기다림
        task = asyncio.create_task(open_relay(session_id, url, risk_client))
        _opening[session_id] = task
    try:
        relay = await asyncio.shield(task)
    finally:
        if task.done():
            _opening.pop(session_id, None)
    _relays.setdefault(session_id, relay)
    return _relays[session_id]


async def close_relay(session_id: str):
    relay = _relays.pop(session_id, None)
    if relay is None:
        return
    try:
        await relay.ws.close()
    except Exception:
        pass
    if relay.reader:
        relay.reader.cancel()
    relay.updated.set()
    if relay.risk_url and relay.risk_client is not None:
        try:
            await relay.risk_client.delete(
                relay.risk_url.rstrip("/") + "/" + relay.risk_session_id, timeout=5)
        except Exception:
            LOG.warning("risk session cleanup deferred to worker expiry")


async def close_idle_relays():
    now = time.monotonic()
    for sid, relay in list(_relays.items()):
        if now - relay.last_used > IDLE_CLOSE_SECONDS:
            LOG.info("voice session %s idle, closing", sid)
            await close_relay(sid)


# ---------- ③ 순서대로 보내기 ----------

async def flush_in_order(relay: Relay):
    while relay.next_index in relay.pending:
        pcm = relay.pending.pop(relay.next_index)
        for i in range(0, len(pcm), PACKET_BYTES):
            await relay.ws.send(pcm[i : i + PACKET_BYTES])
        relay.next_index += 1


# ---------- 입구 ----------

async def wait_for_result(relay: Relay, timeout=RESULT_WAIT_SECONDS):
    """Wait outside the upload lock so subsequent audio keeps reaching ASR."""
    if not relay.updated.is_set() and not relay.finished.is_set():
        try:
            await asyncio.wait_for(relay.updated.wait(), timeout)
        except TimeoutError:
            pass


def take_result(relay: Relay, finished=False):
    """Snapshot and drain notifications without yielding to another coroutine."""
    texts, relay.texts = relay.texts, []
    events, relay.text_events = relay.text_events, []
    now = time.monotonic()
    utterances = [{"utterance_id": event["utterance_id"], "text": event["text"],
                   "end_reason": event["end_reason"],
                   "metrics": {**event["metrics"], "relay_wait_ms": (now - event["received_at"]) * 1000}}
                  for event in events]
    result = {"text": " ".join(texts) if texts else None, "utterances": utterances,
              "analysis": relay.analysis, "finished": finished}
    if relay.risk:
        result.update({key: relay.risk[key] for key in
            ("score", "alert_stage", "alert_level", "alert_label", "model_version", "analysis_status")})
        result["risk_utterance_id"] = relay.risk["utterance_id"]
    elif relay.risk_url:
        result["analysis_status"] = "pending"
    if relay.risk_error:
        result["risk_error"] = relay.risk_error
    relay.updated.clear()
    return result

@router.post("/chunk")
async def receive_chunk(
    request: Request,
    session_id: str = Form(..., min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$"),
    chunk_index: int = Form(..., ge=0),
    is_last: bool = Form(False),
    file: UploadFile = File(...),
):
    settings = request.app.state.settings
    if settings.mock_mode is not None:
        return {"text": None}

    url = voice_ws_url(settings)
    if url is None:
        raise HTTPException(503, "음성 서버 주소(VOICE_WS_URL 또는 AI_SERVER_URL)가 설정되지 않았습니다.")

    data = await file.read()
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(413, "녹음 조각이 너무 큽니다.")
    pcm = await asyncio.to_thread(to_pcm, data)
    pcm = pcm[: len(pcm) - len(pcm) % 2]  # int16 단위로 맞추기

    await close_idle_relays()
    try:
        relay = await get_relay(session_id, url, getattr(request.app.state, "voice_risk_client", None))
    except Exception as exc:
        LOG.warning("voice server connect failed: %s", exc)
        raise HTTPException(502, "음성 서버에 연결할 수 없습니다.")

    async with relay.lock:
        relay.last_used = time.monotonic()
        if relay.error:
            await close_relay(session_id)
            raise HTTPException(502, relay.error)
        relay.pending[chunk_index] = pcm
        if is_last:
            relay.last_index = chunk_index
        try:
            await flush_in_order(relay)
        except Exception as exc:
            await close_relay(session_id)
            raise HTTPException(502, f"음성 서버로 보내지 못했습니다: {exc}")

        done = relay.last_index is not None and relay.next_index > relay.last_index
        if done:  # ⑤ 마지막 조각까지 보냈으면 stop → 남은 문장 받기
            await relay.ws.send(json.dumps({"type": "stop"}))
            try:
                await asyncio.wait_for(relay.finished.wait(), FINISH_TIMEOUT)
            except TimeoutError:
                await close_relay(session_id)
                raise HTTPException(504, "마지막 음성 분석이 제한 시간 내 완료되지 않았습니다.")

        if done:
            if relay.error:
                await close_relay(session_id)
                raise HTTPException(502, relay.error)
            result = take_result(relay, finished=True)
            await close_relay(session_id)
            return result

    # ④ A transcript arriving after upload can answer this request immediately.
    # Never hold relay.lock here: recording/uploading must continue while waiting.
    await wait_for_result(relay)
    async with relay.lock:
        if relay.error:
            await close_relay(session_id)
            raise HTTPException(502, relay.error)
        return take_result(relay)
