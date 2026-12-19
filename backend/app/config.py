"""Application settings loaded from environment variables."""

from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Typed backend configuration."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "sqlite:///./data/optcg_home.db"
    cors_origins: list[str] = ["http://localhost:3000"]
    punk_records_archive_url: str = (
        "https://github.com/buhbbl/punk-records/archive/refs/heads/main.tar.gz"
    )
    allowed_image_hosts: list[str] = [
        "en.onepiece-cardgame.com",
        "asia-en.onepiece-cardgame.com",
    ]
    formats_dir: Path = BACKEND_ROOT / "data" / "formats"
    log_level: str = "INFO"

    @field_validator("formats_dir", mode="before")
    @classmethod
    def _resolve_formats_dir(cls, value: str | Path | None) -> Path:
        if value is None or (isinstance(value, str) and not value.strip()):
            return BACKEND_ROOT / "data" / "formats"
        path = Path(value)
        if not path.is_absolute():
            return (BACKEND_ROOT / path).resolve()
        return path


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
