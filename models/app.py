from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from models.schemas import AnalysisResponse, SMSAnalysisRequest, URLAnalysisRequest
from models.sms.sms_service import analyze_sms
from models.url.service import analyze_url
from models.voice_stt.server import VoiceService, create_router
from models.voice.risk_proxy import router as risk_router


app = FastAPI(title="P-Project03 AI Server", version="0.1.0")
app.include_router(create_router(VoiceService()))
app.include_router(risk_router)


@app.exception_handler(ValueError)
async def value_error_handler(_: Request, exc: ValueError) -> JSONResponse:
    return JSONResponse(status_code=400, content={"error": str(exc)})


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/internal/url", response_model=AnalysisResponse)
def analyze_url_endpoint(payload: URLAnalysisRequest) -> dict:
    return analyze_url(payload.id, payload.url)


@app.post("/internal/sms", response_model=AnalysisResponse)
def analyze_sms_endpoint(payload: SMSAnalysisRequest) -> dict:
    return analyze_sms(payload.id, payload.text)
