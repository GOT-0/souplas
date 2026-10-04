import pytest
from pydantic import SecretStr

from souplas.core.config import Settings


def test_environment_database_url_overrides_dotenv(monkeypatch: pytest.MonkeyPatch) -> None:
    url = "postgresql+asyncpg://check:example-password@127.0.0.1:6543/check"
    monkeypatch.setenv("DATABASE_URL", url)
    settings = Settings()
    assert isinstance(settings.database_url, SecretStr)
    assert settings.database_url.get_secret_value() == url
    assert "example-password" not in repr(settings)
