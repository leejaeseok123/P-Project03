"""Standalone voice app: does not import or load the URL/SMS models."""

from fastapi import FastAPI

from .server import VoiceService, create_router


def create_app(service: VoiceService | None = None):
    service = service if service is not None else VoiceService()
    app = FastAPI(title="P-Project03 Voice Transcription Prototype", version="0.1.0")
    app.state.voice_service = service
    app.include_router(create_router(service))

    @app.get("/health")
    def health():
        return {"status": "ok", "asr_loaded": service._load_task is not None
                and service._load_task.done() and not service._load_task.cancelled()
                and service._load_task.exception() is None}

    return app


app = create_app()
