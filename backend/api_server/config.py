from pathlib import Path

from pydantic import Field, HttpUrl
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env", extra="ignore", env_parse_none_str="none"
    )

    database_url: str = f"sqlite:///{BASE_DIR / 'storage' / 'backend.db'}"
    upload_dir: Path = BASE_DIR / "storage" / "uploads"
    max_upload_bytes: int = Field(default=20 * 1024 * 1024, gt=0)
    # None: regular mode, True: phishing demo, False: normal demo.
    mock_mode: bool | None = None
    ai_server_url: HttpUrl | None = None
    ai_timeout_seconds: float = Field(default=30.0, gt=0, allow_inf_nan=False)
    cors_origins: list[str] = Field(default_factory=list)
