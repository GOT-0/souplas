import runpy
from datetime import UTC, datetime
from pathlib import Path

import pyotp
import pytest
from cryptography.fernet import Fernet
from dotenv import dotenv_values
from pydantic import SecretStr, ValidationError

from souplas.core.config import Settings
from souplas.domains.auth.errors import AuthConfigurationError
from souplas.domains.auth.security import (
    decrypt,
    encrypt,
    hash_password,
    token_hash,
    totp_counter,
    verify_password,
)
from souplas.schemas.auth import RegisterInput


async def test_password_is_argon2_and_verifies() -> None:
    hashed = await hash_password("Example password 1234")
    assert hashed.startswith("$argon2id$")
    assert await verify_password("Example password 1234", hashed)
    assert not await verify_password("Incorrect password", hashed)
    assert not await verify_password("Incorrect password", None)
    assert not await verify_password("Incorrect password", "invalid-hash")


def test_encryption_round_trip_and_wrong_key() -> None:
    settings = Settings(auth_encryption_key=SecretStr(Fernet.generate_key().decode("ascii")))
    encrypted = encrypt(settings, "sample-sensitive-data")
    assert "sample-sensitive-data" not in encrypted
    assert decrypt(settings, encrypted) == "sample-sensitive-data"
    other = Settings(auth_encryption_key=SecretStr(Fernet.generate_key().decode("ascii")))
    with pytest.raises(AuthConfigurationError):
        decrypt(other, encrypted)
    with pytest.raises(AuthConfigurationError):
        encrypt(settings.model_copy(update={"auth_encryption_key": None}), "sample")


def test_totp_window_and_replay() -> None:
    secret = pyotp.random_base32()
    now = datetime(2026, 10, 5, 12, 0, 0, tzinfo=UTC)
    counter = int(now.timestamp()) // 30
    code = pyotp.TOTP(secret).at(now)
    assert totp_counter(secret, code, now, -1) == counter
    assert totp_counter(secret, code, now, counter) is None
    assert totp_counter(secret, "not-otp", now, -1) is None
    assert totp_counter(secret, pyotp.TOTP(secret).at((counter - 2) * 30), now, -1) is None


@pytest.mark.parametrize("password", ["short", "x" * 129])
def test_registration_password_policy(password: str) -> None:
    with pytest.raises(ValidationError):
        RegisterInput(
            email="example@example.org", password=SecretStr(password), display_name="Example"
        )


def test_registration_cannot_choose_role() -> None:
    with pytest.raises(ValidationError):
        RegisterInput.model_validate(
            {
                "email": "example@example.org",
                "password": "Example password 1234",
                "display_name": "Example",
                "role": "admin",
            }
        )


def test_tokens_only_match_their_hash() -> None:
    assert len(token_hash("sample")) == 64
    assert token_hash("sample") != token_hash("Sample")


def test_auth_key_setup_preserves_existing_key_and_does_not_print_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    script = Path(__file__).resolve().parents[1] / "scripts" / "configure_auth.py"
    main = runpy.run_path(str(script))["main"]
    monkeypatch.chdir(tmp_path)
    path = tmp_path / ".env"
    path.write_text("APP_NAME=Example\n", encoding="utf-8")
    main()
    first = dotenv_values(path)["AUTH_ENCRYPTION_KEY"]
    main()
    assert first == dotenv_values(path)["AUTH_ENCRYPTION_KEY"]
    assert first not in capsys.readouterr().out
    path.write_text("AUTH_ENCRYPTION_KEY=invalid\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        main()
    assert dotenv_values(path)["AUTH_ENCRYPTION_KEY"] == "invalid"
