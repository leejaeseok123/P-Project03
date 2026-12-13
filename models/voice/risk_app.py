"""GPU worker for the existing submitted voice model, separate from URL/SMS."""
import asyncio
from contextlib import asynccontextmanager
import json
import os
import uuid

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field

from backend.services.voice import analyzer
from .risk_service import RiskSessions

sessions = RiskSessions()


@asynccontextmanager
async def lifespan(app):
    await asyncio.to_thread(sessions.warm)
    yield


app = FastAPI(title="Submitted voice risk model worker", lifespan=lifespan)


class RiskInput(BaseModel):
    session_id: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    utterance_id: int = Field(ge=1)
    text: str = Field(min_length=1, max_length=4000)


@app.get("/health")
def health():
    return {"status": "ok", "model_version": "voice-learned-early-dual-v1"}


@app.post("/internal/voice/risk")
def score(payload: RiskInput):
    try:
        return sessions.push(payload.session_id, payload.utterance_id, payload.text)
    except ValueError as exc:
        raise HTTPException(409, str(exc))


@app.delete("/internal/voice/risk/{session_id}")
def close(session_id: str):
    sessions.close(session_id)
    return {"status": "closed"}


async def transcribe_via_existing_asr(pcm):
    import websockets
    ws_url = os.environ.get("VOICE_ASR_WS_URL", "ws://127.0.0.1:8001/internal/voice/stream")
    session_id = "file-" + uuid.uuid4().hex
    segments = []
    async with websockets.connect(ws_url, open_timeout=10, max_size=2**20) as ws:
        await ws.send(json.dumps({"type": "start", "session_id": session_id, "encoding": "pcm_s16le", "sample_rate": 16000, "channels": 1}))
        ready = json.loads(await asyncio.wait_for(ws.recv(), 200))
        if ready.get("type") != "ready":
            raise RuntimeError("ASR unavailable")
        async def collect():
            async for message in ws:
                event = json.loads(message)
                if event.get("type") == "transcript" and event.get("text"):
                    segments.append({"text": event["text"], "end": event["audio_end_ms"] / 1000})
                elif event.get("type") == "error":
                    raise RuntimeError(event.get("message", "ASR failed"))
                elif event.get("type") == "finished":
                    return
        reader = asyncio.create_task(collect())
        try:
            for offset in range(0, len(pcm), 6400):
                await ws.send(pcm[offset:offset + 6400])
                await asyncio.sleep(0.02)
            await ws.send(json.dumps({"type": "stop"}))
            await asyncio.wait_for(reader, 300)
        finally:
            if not reader.done():
                reader.cancel()
    if not segments:
        raise ValueError("No speech was transcribed")
    return {"segments": segments, "duration_seconds": len(pcm) / 32000, "model": "Qwen3-ASR-1.7B", "engine": "existing GPU ASR WebSocket"}


def classify_file(transcription):
    with analyzer._INFERENCE_LOCK:
        try:
            return analyzer.analyze_transcription(transcription)
        finally:
            if analyzer.get_model.cache_info().currsize:
                sessions._clear_cache(analyzer.get_model())


@app.post("/internal/voice/file")
async def file_analysis(id: str = Form(...), file: UploadFile = File(...)):
    from backend.api_server.api.voice_chunk import to_pcm
    data = await file.read(20 * 1024 * 1024 + 1)
    if len(data) > 20 * 1024 * 1024:
        raise HTTPException(413, "Audio exceeds 20 MiB")
    pcm = await asyncio.to_thread(to_pcm, data)
    if len(pcm) > 10 * 60 * 32000:
        raise HTTPException(413, "Audio exceeds ten minutes")
    try:
        transcription = await transcribe_via_existing_asr(pcm)
        result = await asyncio.to_thread(classify_file, transcription)
        return {"id": id, **result}
    except ValueError as exc:
        raise HTTPException(400, str(exc))
