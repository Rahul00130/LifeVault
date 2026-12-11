from pathlib import Path
from typing import Literal, Self
from urllib.parse import urlsplit

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[3]
PRIVATE_ROOT = PROJECT_ROOT / ".lifevault"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_ignore_empty=True,
        extra="ignore",
        hide_input_in_errors=True,
    )

    app_name: str = "LifeVault"
    app_env: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    allowed_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    service_profile: Literal["native", "deployment"] = "native"
    database_url: SecretStr | None = None
    local_storage_root: Path = PRIVATE_ROOT / "storage"
    redis_url: SecretStr | None = None
    s3_endpoint_url: str | None = None
    s3_access_key_id: SecretStr | None = None
    s3_secret_access_key: SecretStr | None = None
    s3_bucket: str | None = None
    s3_region: str = "us-east-1"

    @field_validator("local_storage_root")
    @classmethod
    def private_storage_path(cls, value: Path) -> Path:
        path = value if value.is_absolute() else PROJECT_ROOT / value
        if ".." in path.parts:
            raise ValueError("Storage path must not contain parent segments")
        resolved = path.resolve()
        if (
            resolved == PROJECT_ROOT
            or resolved in PROJECT_ROOT.parents
            or (resolved.is_relative_to(PROJECT_ROOT)
                and not resolved.is_relative_to(PRIVATE_ROOT))
        ):
            raise ValueError("Workspace storage must be under .lifevault")
        return path

    @field_validator("allowed_origins")
    @classmethod
    def exact_origins(cls, origins: list[str]) -> list[str]:
        for origin in origins:
            url = urlsplit(origin)
            if (
                url.scheme not in {"http", "https"}
                or not url.hostname
                or url.username
                or url.password
                or origin != f"{url.scheme}://{url.netloc}"
                or "*" in origin
            ):
                raise ValueError("Use exact HTTP(S) origins without a path")
        return origins

    @model_validator(mode="after")
    def production_origins(self) -> Self:
        if self.app_env == "production" and any(
            not origin.startswith("https://") for origin in self.allowed_origins
        ):
            raise ValueError("Production CORS origins must use HTTPS")
        return self
