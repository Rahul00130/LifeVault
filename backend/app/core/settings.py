from pathlib import Path
from typing import Literal, Self
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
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
    document_key_root: Path | None = None
    vault_live_uploads: bool = False
    vault_test_scanner: bool = False
    vault_clamav_executable: Path | None = None
    vault_clamav_database: Path | None = None
    vault_max_file_bytes: int = Field(25 * 1024 * 1024, ge=1024, le=100 * 1024 * 1024)
    vault_quota_bytes: int = Field(512 * 1024 * 1024, ge=1024, le=64 * 1024**3)
    ocr_tesseract_executable: Path | None = None
    ocr_tessdata_directory: Path | None = None
    ocr_max_pages: int = Field(12, ge=1, le=12)
    ocr_live_processing: bool = False
    reminder_smtp_enabled: bool = False
    sharing_enabled: bool = False
    public_links_enabled: bool = False
    local_mode: Literal["off", "personal", "demo"] = "off"

    @property
    def sharing_available(self) -> bool:
        return self.app_env == "test" or self.local_mode == "personal" or (
            self.app_env == "production" and self.sharing_enabled)

    @property
    def public_links_available(self) -> bool:
        return self.app_env == "test" or self.local_mode == "personal" or (
            self.sharing_available and self.public_links_enabled)

    @model_validator(mode="after")
    def sharing_policy(self) -> Self:
        if self.local_mode != "off":
            from sqlalchemy import make_url
            import os
            demo = self.local_mode == "demo"
            root = Path(os.environ["LOCALAPPDATA"]) / "LifeVault"
            if demo:
                root /= "Hackathon"
            url = make_url(self.database_url.get_secret_value()) if self.database_url else None
            if (not url or url.drivername != "postgresql+psycopg" or url.host != "127.0.0.1"
                    or url.port != (55434 if demo else 5432) or url.query
                    or url.database != ("lifevault_test_hackathon" if demo else "lifevault")
                    or url.username != "lifevault_app" or self.app_env != ("test" if demo else "development")
                    or self.local_storage_root.resolve() != (root / "storage").resolve()
                    or not self.document_key_root or self.document_key_root.resolve() != (root / "document-keys").resolve()
                    or self.allowed_origins != ["http://127.0.0.1:5173"]
                    or self.vault_test_scanner != demo or self.vault_live_uploads or self.ocr_live_processing
                    or self.reminder_smtp_enabled or self.service_profile != "native"):
                raise ValueError("Invalid local LifeVault environment")
        if self.public_links_enabled and not self.sharing_enabled:
            raise ValueError("External links require sharing")
        if self.sharing_enabled and (self.app_env != "production" or not self.document_key_root
                                     or self.vault_test_scanner):
            raise ValueError("Sharing activation requires a protected production registry")
        return self

    @field_validator("ocr_tesseract_executable", "ocr_tessdata_directory")
    @classmethod
    def external_ocr_path(cls, path):
        if path is not None and path.drive.startswith("\\\\"):
            raise ValueError("OCR paths must use a local Windows filesystem")
        return cls.external_key_path(path)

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

    @field_validator("document_key_root")
    @classmethod
    def external_key_path(cls, path):
        if path is not None and (not path.is_absolute() or ".." in path.parts
                or path.resolve().is_relative_to(PROJECT_ROOT) or PROJECT_ROOT.is_relative_to(path.resolve())):
            raise ValueError("Use a dedicated document key directory outside the workspace")
        return path

    @model_validator(mode="after")
    def separate_document_keys(self):
        if self.document_key_root is not None:
            keys, storage = self.document_key_root.resolve(), self.local_storage_root.resolve()
            if storage.is_relative_to(keys) or keys.is_relative_to(storage):
                raise ValueError("Document keys and ciphertext must use separate directories")
        return self

    @model_validator(mode="after")
    def guarded_vault_configuration(self):
        if self.vault_clamav_executable is not None and not self.vault_clamav_executable.is_absolute():
            raise ValueError("Configure an absolute ClamAV executable path")
        if self.vault_clamav_database is not None:
            self.external_key_path(self.vault_clamav_database)
        if self.vault_test_scanner:
            from sqlalchemy import make_url
            database = make_url(self.database_url.get_secret_value()).database if self.database_url else None
            if self.app_env != "test" or not database or not database.startswith("lifevault_test_") or self.vault_live_uploads:
                raise ValueError("Synthetic scanning requires an isolated test database")
        return self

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
