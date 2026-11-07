import asyncio
import hashlib
import secrets
from datetime import UTC, datetime

import pyotp
from cryptography.fernet import Fernet, InvalidToken
from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError

from souplas.core.config import Settings
from souplas.domains.auth.errors import AuthConfigurationError

password_hasher = PasswordHash.recommended()
dummy_hash = password_hasher.hash(secrets.token_urlsafe(32))


def utcnow() -> datetime:
    return datetime.now(UTC)


def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


async def hash_password(password: str) -> str:
    return await asyncio.to_thread(password_hasher.hash, password)


async def verify_password(password: str, hashed: str | None) -> bool:
    try:
        return await asyncio.to_thread(password_hasher.verify, password, hashed or dummy_hash)
    except (UnknownHashError, ValueError):
        await asyncio.to_thread(password_hasher.verify, password, dummy_hash)
        return False


def cipher(settings: Settings) -> Fernet:
    if settings.auth_encryption_key is None:
        raise AuthConfigurationError()
    try:
        return Fernet(settings.auth_encryption_key.get_secret_value().encode("ascii"))
    except (ValueError, UnicodeError) as exc:
        raise AuthConfigurationError() from exc


def encrypt(settings: Settings, value: str) -> str:
    return cipher(settings).encrypt(value.encode("utf-8")).decode("ascii")


def decrypt(settings: Settings, value: str) -> str:
    try:
        return cipher(settings).decrypt(value.encode("ascii")).decode("utf-8")
    except (InvalidToken, UnicodeError) as exc:
        raise AuthConfigurationError() from exc


def totp_counter(secret: str, code: str, now: datetime, last_counter: int) -> int | None:
    if len(code) != 6 or not code.isascii() or not code.isdecimal():
        return None
    current = int(now.timestamp()) // 30
    totp = pyotp.TOTP(secret)
    for counter in (current, current - 1, current + 1):
        if counter > last_counter and secrets.compare_digest(totp.at(counter * 30), code):
            return counter
    return None
