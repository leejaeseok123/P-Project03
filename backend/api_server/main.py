import argparse
import asyncio
import logging
import os
from contextlib import asynccontextmanager

# Keep the existing direct-script command working; package/module imports
# everywhere else resolve from the project root, including Uvicorn reload.
if __package__ in (None, ""):
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from backend.api_server.api.analysis import router as analysis_router
from backend.api_server.api.health import router as health_router
from backend.api_server.api.voice_chunk import router as voice_router
from backend.api_server.api.voice_chunk import close_relay, _relays
from backend.api_server.config import BASE_DIR, Settings
from backend.api_server.database import Store

def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        store = Store(settings.database_url)
        risk_client = None
        try:
            store.initialize()
            settings.upload_dir.mkdir(parents=True, exist_ok=True)
            app.state.store = store
            if settings.mock_mode is None and os.environ.get("VOICE_RISK_URL"):
                import httpx
                # Certificate/client initialization can block on Windows. Do it
                # once before serving requests, away from the event loop.
                risk_client = await asyncio.to_thread(
                    httpx.AsyncClient, timeout=60, trust_env=False,
                )
            app.state.voice_risk_client = risk_client
            logging.getLogger("uvicorn.error").info(
                "Mock mode: %s",
                "disabled"
                if settings.mock_mode is None
                else ("phishing" if settings.mock_mode else "normal"),
            )
            yield
        finally:
            for session_id in list(_relays):
                await close_relay(session_id)
            if risk_client is not None:
                await risk_client.aclose()
            store.engine.dispose()

    app = FastAPI(
        title="보이스피싱 감지 API",
        description="분석 요청 접수 및 결과·이력 조회 REST API (음성 분석 함수·URL·SMS AI 연동)",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        return JSONResponse(
            {"error": str(exc.detail)}, status_code=exc.status_code, headers=exc.headers
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        message = "; ".join(
            f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()
        )
        return JSONResponse({"error": message}, status_code=422)

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, exc: Exception):
        logging.getLogger(__name__).exception("Unhandled API error")
        return JSONResponse(
            {"error": "서버 처리 중 오류가 발생했습니다."}, status_code=500
        )

    app.include_router(health_router)
    app.include_router(analysis_router)
    app.include_router(voice_router)         
    return app


app = create_app()


def main():
    parser = argparse.ArgumentParser(description="분석 API 서버 실행")
    parser.add_argument(
        "--mock",
        type=str.lower,
        choices=("true", "false"),
        default=None,
        help="음성·문자·URL mock 결과: true=피싱, false=정상 (생략 시 일반 모드)",
    )
    parser.add_argument("--host", default="127.0.0.1", help="서버 바인딩 주소")
    parser.add_argument("--port", type=int, default=8000, help="서버 포트")
    parser.add_argument(
        "--reload", action="store_true", help="코드 변경 시 자동 재시작"
    )
    args = parser.parse_args()

    # Uvicorn's reload process imports the app again; inherit the selected mode.
    os.environ["MOCK_MODE"] = args.mock if args.mock is not None else "none"

    import uvicorn

    uvicorn.run(
        "backend.api_server.main:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        reload_dirs=[str(BASE_DIR)] if args.reload else None,
    )


if __name__ == "__main__":
    main()
