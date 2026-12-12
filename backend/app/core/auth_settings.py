from pathlib import Path
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.settings import PROJECT_ROOT


class AuthSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env.auth", env_prefix="AUTH_", extra="ignore",
        hide_input_in_errors=True, env_ignore_empty=True,
    )

    signing_key: SecretStr | None = None
    encryption_key: SecretStr | None = None
    digest_key: SecretStr | None = None
    issuer: str = "lifevault"
    audience: str = "lifevault-web"
    web_origin: str = "http://127.0.0.1:5173"
    secure_cookies: bool = False
    access_seconds: int = Field(300, ge=60, le=900)
    refresh_seconds: int = Field(604800, ge=900, le=2592000)
    verification_seconds: int = Field(3600, ge=300, le=86400)
    reset_seconds: int = Field(1800, ge=300, le=3600)
    account_limit: int = Field(8, ge=2, le=50)
    network_limit: int = Field(40, ge=5, le=500)
    window_seconds: int = Field(300, ge=60, le=900)
    resend_seconds: int = Field(60, ge=30, le=600)
    mail_directory: Path | None = None
    smtp_host: str | None = None
    smtp_port: int = Field(587, ge=1, le=65535)
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    mail_from: str = "lifevault@localhost"

    @model_validator(mode="after")
    def validate_origin(self):
        origin = urlsplit(self.web_origin)
        if (origin.scheme not in ("http", "https") or not origin.hostname
                or origin.username or origin.password
                or self.web_origin != f"{origin.scheme}://{origin.netloc}"):
            raise ValueError("AUTH_WEB_ORIGIN must be an exact HTTP(S) origin")
        if not self.secure_cookies and (
            origin.scheme != "http" or origin.hostname not in {"localhost", "127.0.0.1", "::1"}
        ):
            raise ValueError("Insecure cookies are allowed for loopback HTTP development only")
        if bool(self.smtp_username) != bool(self.smtp_password):
            raise ValueError("Configure both SMTP login fields together")
        return self
