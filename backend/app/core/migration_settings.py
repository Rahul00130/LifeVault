"""Settings read only by migrations and reference seeding."""

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.settings import PROJECT_ROOT


class MigrationSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env.migration",
        env_ignore_empty=True,
        extra="ignore",
        hide_input_in_errors=True,
    )

    migration_database_url: SecretStr | None = None
