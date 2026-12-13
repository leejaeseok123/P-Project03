from contextlib import nullcontext
from pathlib import Path
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, BackgroundTasks, File, HTTPException, Query, Request, UploadFile

from backend.api_server.ai_client import analyze_in_background
from backend.api_server.mock_data import MOCK_SMS_ID, MOCK_URL_ID, MOCK_VOICE_ID, mock_result
from backend.api_server.schemas import (
    AcceptedAnalysis,
    AnalysisResult,
    AnalysisStatus,
    AnalysisType,
    ErrorResponse,
    HistoryResponse,
    SmsRequest,
    UrlRequest,
)

router = APIRouter(
    prefix="/api",
    tags=["analysis"],
    responses={
        422: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
    },
)


@router.post("/sms", response_model=AcceptedAnalysis, status_code=202)
def submit_sms(body: SmsRequest, request: Request, background_tasks: BackgroundTasks):
    if request.app.state.settings.mock_mode is not None:
        return AcceptedAnalysis(id=MOCK_SMS_ID)
    return submit_text_analysis("sms", {"text": body.text}, request, background_tasks)


@router.post("/url", response_model=AcceptedAnalysis, status_code=202)
def submit_url(body: UrlRequest, request: Request, background_tasks: BackgroundTasks):
    if request.app.state.settings.mock_mode is not None:
        return AcceptedAnalysis(id=MOCK_URL_ID)
    return submit_text_analysis("url", {"url": str(body.url)}, request, background_tasks)


def submit_text_analysis(kind, payload, request, background_tasks):
    store = request.app.state.store
    settings = request.app.state.settings
    analysis_id = store.create(kind, payload)
    if settings.ai_server_url is not None:
        background_tasks.add_task(
            analyze_in_background, store, settings, analysis_id, kind, payload
        )
    return AcceptedAnalysis(id=analysis_id)


@router.post(
    "/voice",
    response_model=AcceptedAnalysis,
    status_code=202,
    responses={
        400: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        415: {"model": ErrorResponse},
    },
)
def submit_voice(
    request: Request,
    background_tasks: BackgroundTasks,
    file: Annotated[UploadFile, File()],
):
    settings = request.app.state.settings
    extension = Path(file.filename or "").suffix.lower()
    content_types = {".wav": "audio/wav", ".mp3": "audio/mpeg", ".m4a": "audio/mp4"}
    path = None
    try:
        if extension not in content_types:
            raise HTTPException(415, "WAV, MP3, M4A 파일만 업로드할 수 있습니다.")
        is_mock = settings.mock_mode is not None
        analysis_id = str(MOCK_VOICE_ID) if is_mock else str(uuid4())
        if not is_mock:
            path = settings.upload_dir / f"{analysis_id}{extension}"
        size = 0
        with path.open("xb") if path else nullcontext() as destination:
            while chunk := file.file.read(1024 * 1024):
                size += len(chunk)
                if size > settings.max_upload_bytes:
                    raise HTTPException(
                        413, "음성 파일이 업로드 용량 제한을 초과했습니다."
                    )
                if destination is not None:
                    destination.write(chunk)
        if size == 0:
            raise HTTPException(400, "빈 음성 파일은 분석할 수 없습니다.")
        if is_mock:
            return AcceptedAnalysis(id=MOCK_VOICE_ID)
        payload = {"path": str(path), "content_type": content_types[extension]}
        store = request.app.state.store
        store.create("voice", payload, analysis_id)
        background_tasks.add_task(
            analyze_in_background, store, settings, analysis_id, "voice", payload
        )
        return AcceptedAnalysis(id=analysis_id)
    except Exception:
        if path is not None:
            path.unlink(missing_ok=True)
        raise
    finally:
        file.file.close()


@router.get(
    "/result/{id}",
    response_model=AnalysisResult,
    responses={404: {"model": ErrorResponse}},
)
def get_result(id: UUID, request: Request):
    mock_mode = request.app.state.settings.mock_mode
    if mock_mode is not None:
        result = mock_result(id, mock_mode)
        if result is not None:
            return result
    result = request.app.state.store.get(str(id))
    if result is None:
        raise HTTPException(404, "분석 결과를 찾을 수 없습니다.")
    return result


@router.get("/history", response_model=HistoryResponse)
def get_history(
    request: Request,
    type: AnalysisType | None = None,
    status: AnalysisStatus | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    return request.app.state.store.history(type, status, limit, offset)
