"""실시간 음성 조각 입구: POST /api/voice/chunk  (작성: 김도원)

앱이 녹음하면서 1초마다 보내는 파일을 받아, 재석 음성 서버(WebSocket)로 이어서 보낸다.

    앱 ──(1초 파일)──▶ /api/voice/chunk
                         ① 통화(session_id)마다 음성 서버와 WebSocket 연결을 하나 열어 둠
                         ② 파일 → PCM(16kHz, mono, 16bit) 변환
                            - iPhone WAV: 헤더만 떼면 됨 (표준 라이브러리 wave)
                            - Android m4a: PyAV(av)로 디코딩
                         ③ 0.2초(6400바이트)씩 잘라서 음성 서버로 전송
                         ④ 전사문마다 통화별 A.X 분석 후 누적 전사·위험 단계를 돌려줌
                         ⑤ is_last=true 이면 stop 을 보내고 남은 문장까지 받은 뒤 연결 종료

음성 서버 규칙: llm/voice/README.md 의 "WebSocket protocol v1" (feature/voice-api)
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


@dataclass
class Relay:
    """통화 1번(session_id)에 대한 음성 서버 연결 상태."""

    ws: object
    texts: list[str] = field(default_factory=list)  # 아직 앱에 안 돌려준 문장
    error: str | None = None
    finished: asyncio.Event = field(default_factory=asyncio.Event)
    pending: dict[int, bytes] = field(default_factory=dict)  # 순서가 뒤바뀌어 도착한 조각
    next_index: int = 0
    last_index: int | None = None
    last_used: float = field(default_factory=time.monotonic)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    reader: asyncio.Task | None = None
    classifier: LiveVoiceAnalysis = field(default_factory=LiveVoiceAnalysis)
    analysis: dict | None = None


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
                # 여기서 모델 호출
                analysis = await asyncio.to_thread(relay.classifier.push, event["text"])
                relay.analysis = analysis
                relay.texts.append(event["text"])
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


async def open_relay(session_id: str, url: str) -> Relay:
    import websockets

    ws = await websockets.connect(url, open_timeout=10, max_size=2**20)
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
    relay = Relay(ws=ws)
    relay.reader = asyncio.create_task(read_loop(relay))
    return relay


async def get_relay(session_id: str, url: str) -> Relay:
    if session_id in _relays:
        return _relays[session_id]
    task = _opening.get(session_id)
    if task is None:  # 첫 조각이 연결을 여는 동안 다음 조각은 같은 연결을 기다림
        task = asyncio.create_task(open_relay(session_id, url))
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
        relay = await get_relay(session_id, url)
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

        if relay.error:
            await close_relay(session_id)
            raise HTTPException(502, relay.error)

        # ④ 지금까지 도착한 문장 돌려주기
        texts, relay.texts = relay.texts, []
        analysis = relay.analysis
        if done:
            await close_relay(session_id)

    return {"text": " ".join(texts) if texts else None, "analysis": analysis, "finished": done}
