from app.core.migration_settings import MigrationSettings
from app.core.settings import Settings


def test_migration_settings_are_separate_from_runtime(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("MIGRATION_DATABASE_URL", raising=False)
    runtime = tmp_path / ".env"
    migration = tmp_path / ".env.migration"
    runtime.write_text("DATABASE_URL=runtime-fixture\nMIGRATION_DATABASE_URL=legacy-fixture\n", encoding="utf-8")
    migration.write_text("MIGRATION_DATABASE_URL=migration-fixture\n", encoding="utf-8")

    assert Settings(_env_file=runtime).database_url.get_secret_value() == "runtime-fixture"
    monkeypatch.setenv("MIGRATION_DATABASE_URL", "inherited-fixture")
    assert not hasattr(Settings(_env_file=runtime), "migration_database_url")
    monkeypatch.delenv("MIGRATION_DATABASE_URL")
    assert MigrationSettings(_env_file=migration).migration_database_url.get_secret_value() == "migration-fixture"
