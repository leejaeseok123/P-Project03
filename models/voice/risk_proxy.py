"""Loopback proxy from the lightweight URL/SMS API to the GPU voice worker."""
import os
from urllib.parse import quote

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse
import httpx
from pydantic import BaseModel, Field

router = APIRouter()


class RiskInput(BaseModel):
    session_id: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    utterance_id: int = Field(ge=1)
    text: str = Field(min_length=1, max_length=4000)


def worker_url():
    return os.environ.get("VOICE_RISK_WORKER_URL", "http://127.0.0.1:8005").rstrip("/")


@router.post("/internal/voice/risk")
async def score(payload: RiskInput):
    async with httpx.AsyncClient(timeout=60, trust_env=False) as client:
        response = await client.post(worker_url() + "/internal/voice/risk", json=payload.model_dump())
    return JSONResponse(response.json(), status_code=response.status_code)


@router.delete("/internal/voice/risk/{session_id}")
async def close(session_id: str):
    async with httpx.AsyncClient(timeout=10, trust_env=False) as client:
        response = await client.delete(worker_url() + "/internal/voice/risk/" + quote(session_id, safe=""))
    return JSONResponse(response.json(), status_code=response.status_code)


@router.post("/internal/voice/file")
async def file_analysis(id: str = Form(...), file: UploadFile = File(...)):
    data = await file.read(20 * 1024 * 1024 + 1)
    if len(data) > 20 * 1024 * 1024:
        raise HTTPException(413, "Audio exceeds 20 MiB")
    async with httpx.AsyncClient(timeout=900, trust_env=False) as client:
        response = await client.post(worker_url() + "/internal/voice/file", data={"id": id}, files={"file": (file.filename or "audio.wav", data, file.content_type or "audio/wav")})
    return JSONResponse(response.json(), status_code=response.status_code)
