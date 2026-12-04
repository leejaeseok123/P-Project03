import asyncio
import json
import logging
import time
from dataclasses import dataclass

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from typing import Literal

from .asr import QwenASR
from .audio import SAMPLE_RATE, Segmenter, Utterance
from .config import VoiceSettings

LOG = logging.getLogger(__name__)


class VoiceError(Exception):
    def __init__(self, code: str, message: str, close_code: int = 1008):
        super().__init__(message)
        self.code, self.message, self.close_code = code, message, close_code


class Start(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["start"]
    session_id: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    encoding: Literal["pcm_s16le"]
    sample_rate: Literal[16000]
    channels: Literal[1]


class VoiceService:
    """One model per process; in-flight CUDA work retains its lock on disconnect."""

    def __init__(self, asr=None, settings: VoiceSettings | None = None):
        self.asr = asr if asr is not None else QwenASR()
        self.settings = settings or VoiceSettings.from_env()
        self.sessions: set[str] = set()
        self._load_task = None
        self._inference_lock = asyncio.Lock()

    def reserve(self, session_id):
        if session_id in self.sessions:
            raise VoiceError("session_in_use", "Session ID is already active")
        if len(self.sessions) >= self.settings.max_sessions:
            raise VoiceError("server_busy", "Too many active sessions", 1013)
        self.sessions.add(session_id)

    async def initialize(self):
        if self._load_task is None:
            self._load_task = asyncio.create_task(asyncio.to_thread(self.asr.load))
            # Always retrieve failures, including when the initializing client disconnects.
            self._load_task.add_done_callback(lambda task: task.exception() if not task.cancelled() else None)
        load_task = self._load_task
        try:
            await asyncio.wait_for(asyncio.shield(load_task), self.settings.model_load_timeout)
        except TimeoutError:
            raise VoiceError("model_loading", "Model is still loading; retry later", 1013)
        except Exception:
            LOG.exception("Voice ASR initialization failed")
            if self._load_task is load_task:
                self._load_task = None
            raise VoiceError("asr_unavailable", "ASR unavailable; check server dependencies and cached model", 1011)

    async def transcribe(self, pcm):
        started = time.perf_counter()
        try:
            await asyncio.wait_for(self._inference_lock.acquire(), self.settings.inference_wait_timeout)
        except TimeoutError:
            raise VoiceError("server_busy", "Inference queue wait exceeded limit", 1013)
        inference_started = time.perf_counter()
        job = asyncio.create_task(asyncio.to_thread(self.asr.transcribe, pcm))

        def release(completed):
            if not completed.cancelled():
                completed.exception()
            self._inference_lock.release()

        try:
            text = await asyncio.shield(job)
            if not isinstance(text, str):
                raise TypeError("ASR returned a non-string transcript")
            return text, (inference_started - started) * 1000, (time.perf_counter() - inference_started) * 1000
        except asyncio.CancelledError:
            raise
        except Exception:
            LOG.exception("Voice ASR transcription failed")
            raise VoiceError("asr_failed", "Transcription failed; check server logs", 1011)
        finally:
            # Cancelling an await cannot stop an already-running CUDA operation.
            # Keep the shared lock until the actual thread completes.
            if job.done():
                release(job)
            else:
                job.add_done_callback(release)


def control_message(message):
    text = message.get("text")
    if text is None or len(text.encode("utf-8")) > 4096:
        raise VoiceError("invalid_control", "Expected a JSON control message of at most 4096 bytes")
    try:
        result = json.loads(text)
    except (ValueError, RecursionError):
        raise VoiceError("invalid_control", "Invalid JSON control message")
    if not isinstance(result, dict):
        raise VoiceError("invalid_control", "Control message must be an object")
    return result


async def receive(websocket, timeout):
    try:
        message = await asyncio.wait_for(websocket.receive(), timeout)
    except TimeoutError:
        raise VoiceError("idle_timeout", "No message received within the allowed interval")
    if message["type"] == "websocket.disconnect":
        raise WebSocketDisconnect(message.get("code", 1000))
    return message


@dataclass(frozen=True)
class PendingUtterance:
    audio: Utterance
    number: int
    enqueued_at: float


def create_router(service: VoiceService) -> APIRouter:
    router = APIRouter()

    @router.websocket("/internal/voice/stream")
    async def voice_stream(websocket: WebSocket):
        await websocket.accept()
        settings = service.settings
        session_id = None
        reserved = False
        tasks = []
        started = time.perf_counter()
        try:
            first = control_message(await receive(websocket, settings.start_timeout))
            try:
                start = Start.model_validate(first)
            except ValidationError:
                raise VoiceError("invalid_start", "Expected start with session_id, pcm_s16le, 16000 Hz and one channel")
            session_id = start.session_id
            service.reserve(session_id)
            reserved = True
            await service.initialize()
            await websocket.send_json({
                "type": "ready", "session_id": session_id,
                "encoding": "pcm_s16le", "sample_rate": SAMPLE_RATE, "channels": 1,
                "mode": "utterance_final", "vad": "rms_gate",
                "max_packet_bytes": settings.max_packet_bytes,
                "silence_ms": settings.silence_ms,
                "max_utterance_ms": settings.max_utterance_ms,
            })
            queue = asyncio.Queue(maxsize=settings.queue_size)
            segmenter = Segmenter(settings)
            counts = {"utterances": 0, "transcripts": 0, "audio_bytes": 0}
            session_deadline = time.perf_counter() + settings.max_session_seconds

            def enqueue(segments):
                for segment in segments:
                    item = PendingUtterance(segment, counts["utterances"] + 1, time.perf_counter())
                    try:
                        queue.put_nowait(item)
                    except asyncio.QueueFull:
                        raise VoiceError("backpressure", "Audio processing is falling behind; session stopped", 1013)
                    counts["utterances"] += 1

            async def receiver():
                while True:
                    remaining = session_deadline - time.perf_counter()
                    if remaining <= 0:
                        raise VoiceError("session_limit", "Maximum session wall duration reached")
                    message = await receive(websocket, min(settings.idle_timeout, remaining))
                    if message.get("bytes") is not None:
                        pcm = message["bytes"]
                        if not pcm or len(pcm) % 2 or len(pcm) > settings.max_packet_bytes:
                            raise VoiceError("invalid_audio", "Expected a nonempty even-length PCM packet within max_packet_bytes")
                        counts["audio_bytes"] += len(pcm)
                        if counts["audio_bytes"] > settings.max_session_seconds * SAMPLE_RATE * 2:
                            raise VoiceError("session_limit", "Maximum session audio duration reached")
                        enqueue(segmenter.feed(pcm))
                    else:
                        control = control_message(message)
                        if control != {"type": "stop"}:
                            raise VoiceError("invalid_control", "After ready, send binary PCM or exactly {type: stop}")
                        enqueue(segmenter.flush())
                        return

            async def worker():
                while True:
                    item = await queue.get()
                    if item is None:
                        return
                    text, gpu_wait_ms, inference_ms = await service.transcribe(item.audio.pcm)
                    now = time.perf_counter()
                    audio_ms = len(item.audio.pcm) / (SAMPLE_RATE * 2) * 1000
                    await websocket.send_json({
                        "type": "transcript", "session_id": session_id,
                        "utterance_id": item.number, "text": text, "is_final": True,
                        "audio_start_ms": item.audio.start_sample / SAMPLE_RATE * 1000,
                        "audio_end_ms": item.audio.end_sample / SAMPLE_RATE * 1000,
                        "end_reason": item.audio.reason,
                        "metrics": {
                            "queue_ms": max(0, (now - item.enqueued_at) * 1000 - gpu_wait_ms - inference_ms),
                            "gpu_wait_ms": gpu_wait_ms, "inference_ms": inference_ms,
                            "segment_to_result_ms": (now - item.enqueued_at) * 1000,
                            "audio_ms": audio_ms, "rtf": inference_ms / audio_ms,
                        },
                    })
                    counts["transcripts"] += 1

            receiver_task = asyncio.create_task(receiver())
            worker_task = asyncio.create_task(worker())
            tasks = [receiver_task, worker_task]
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            if worker_task in done:
                await worker_task  # Propagate ASR or send failures immediately.
            await receiver_task

            async def drain():
                await queue.put(None)
                await worker_task

            try:
                await asyncio.wait_for(drain(), settings.drain_timeout)
            except TimeoutError:
                raise VoiceError("drain_timeout", "Final transcription did not finish within the drain limit", 1013)
            await websocket.send_json({
                "type": "finished", "session_id": session_id,
                **counts, "duration_ms": (time.perf_counter() - started) * 1000,
            })
            await websocket.close(code=1000)
        except WebSocketDisconnect:
            pass
        except VoiceError as error:
            try:
                await websocket.send_json({"type": "error", "session_id": session_id,
                                           "code": error.code, "message": error.message})
                await websocket.close(code=error.close_code)
            except (WebSocketDisconnect, RuntimeError, OSError):
                pass
        except Exception:
            LOG.exception("Voice WebSocket failed")
            try:
                await websocket.close(code=1011)
            except (WebSocketDisconnect, RuntimeError, OSError):
                pass
        finally:
            for task in tasks:
                if not task.done():
                    task.cancel()
            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)
            if reserved:
                service.sessions.discard(session_id)

    return router
