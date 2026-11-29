import asyncio
import smtplib
from datetime import timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest
from pydantic import SecretStr, ValidationError
from sqlalchemy import select, update

from conftest import AuthDatabase
from souplas.core.config import Settings
from souplas.domains.auth import mail
from souplas.domains.auth.security import utcnow
from souplas.models.auth import AuthMail


def test_plain_smtp_only_for_local_capture_and_timeout_is_configurable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    smtp = MagicMock()
    smtp.__enter__.return_value = smtp
    factory = MagicMock(return_value=smtp)
    monkeypatch.setattr(mail.smtplib, "SMTP", factory)
    settings = Settings(
        smtp_host="localhost",
        smtp_from="capture@example.org",
        smtp_security="none",
        smtp_username=None,
        smtp_password=None,
        smtp_timeout_seconds=3,
    )
    mail.deliver_smtp(
        settings, {"recipient": "reader@example.org", "subject": "Test", "body": "Test"}
    )
    smtp.starttls.assert_not_called()
    smtp.login.assert_not_called()
    assert factory.call_args.kwargs["timeout"] == 3
    with pytest.raises(ValidationError):
        Settings(app_env="production", smtp_security="none")
    with pytest.raises(ValidationError):
        Settings(smtp_security="none", smtp_host="smtp.example.org")
    with pytest.raises(ValidationError):
        Settings(smtp_security="none", smtp_username="reader", smtp_password="secret")
    with pytest.raises(ValidationError):
        Settings(smtp_username="reader", smtp_password=None)


def smtp_settings(db: AuthDatabase) -> Settings:
    return db.settings.model_copy(
        update={"smtp_host": "smtp.example.org", "smtp_from": "no-reply@example.org"}
    )


async def test_auth_retries_are_delayed_bounded_and_errors_redacted(
    auth_db: AuthDatabase,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    async with auth_db.service() as service:
        await service.register("reader@example.org", "Example password 1234", "Reader")
    token = await auth_db.latest_token()
    delivery = MagicMock(side_effect=TimeoutError("secret-provider-response:" + token))
    monkeypatch.setattr(mail, "deliver_smtp", delivery)
    now = utcnow()
    settings = smtp_settings(auth_db).model_copy(update={"mail_max_attempts": 3})
    for attempt in range(1, 4):
        assert (
            await mail.send_pending_mail(
                settings, auth_db.factory, clock=lambda current=now: current
            )
            == 0
        )
        row = (await auth_db.connection.execute(select(AuthMail.__table__))).mappings().one()
        assert row["attempts"] == attempt and row["last_error"] == "TimeoutError"
        assert (
            await mail.send_pending_mail(
                settings, auth_db.factory, clock=lambda current=now: current
            )
            == 0
        )
        if attempt < 3:
            assert row["next_attempt_at"] == now + timedelta(seconds=60 * 2 ** (attempt - 1))
            now = row["next_attempt_at"]
        else:
            assert row["discarded_at"] and row["payload_ciphertext"] is None
    assert delivery.call_count == 3
    assert len({call.args[1]["message_id"] for call in delivery.call_args_list}) == 1
    captured = capsys.readouterr()
    assert token not in captured.out + captured.err + caplog.text
    assert "secret-provider-response" not in captured.out + captured.err + caplog.text


@pytest.mark.parametrize("consume", [False, True])
async def test_obsolete_auth_tokens_are_not_delivered(
    auth_db: AuthDatabase,
    monkeypatch: pytest.MonkeyPatch,
    consume: bool,
) -> None:
    async with auth_db.service() as service:
        await service.register("reader@example.org", "Example password 1234", "Reader")
        old = await auth_db.latest_token()
        if consume:
            await service.verify_email(old)
        else:
            await service.request_action("reader@example.org", "verify_email")
    delivered = []
    monkeypatch.setattr(mail, "deliver_smtp", lambda settings, payload: delivered.append(payload))
    assert await mail.send_pending_mail(smtp_settings(auth_db), auth_db.factory) == (
        0 if consume else 1
    )
    assert all(old not in payload["body"] for payload in delivered)


async def test_auth_crashes_exhaust_retry_budget(
    auth_db: AuthDatabase,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with auth_db.service() as service:
        await service.register("reader@example.org", "Example password 1234", "Reader")
    monkeypatch.setattr(mail.asyncio, "to_thread", AsyncMock(side_effect=asyncio.CancelledError))
    now = utcnow()
    for _ in range(5):
        with pytest.raises(asyncio.CancelledError):
            await mail.send_pending_mail(
                smtp_settings(auth_db), auth_db.factory, clock=lambda current=now: current
            )
        now += timedelta(minutes=3)
    assert (
        await mail.send_pending_mail(smtp_settings(auth_db), auth_db.factory, clock=lambda: now)
        == 0
    )
    row = (await auth_db.connection.execute(select(AuthMail.__table__))).mappings().one()
    assert row["attempts"] == 5 and row["last_error"] == "attempt_limit"
    assert row["payload_ciphertext"] is None


async def test_auth_stale_worker_cannot_acknowledge_reclaimed_delivery(
    auth_db: AuthDatabase,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with auth_db.service() as service:
        await service.register("reader@example.org", "Example password 1234", "Reader")
    now = utcnow()

    async def reclaim(*args: object) -> None:
        monkeypatch.setattr(
            mail.asyncio, "to_thread", AsyncMock(side_effect=asyncio.CancelledError)
        )
        with pytest.raises(asyncio.CancelledError):
            await mail.send_pending_mail(
                smtp_settings(auth_db), auth_db.factory, clock=lambda: now + timedelta(minutes=3)
            )

    monkeypatch.setattr(mail.asyncio, "to_thread", reclaim)
    assert (
        await mail.send_pending_mail(smtp_settings(auth_db), auth_db.factory, clock=lambda: now)
        == 0
    )
    row = (await auth_db.connection.execute(select(AuthMail.__table__))).mappings().one()
    assert row["attempts"] == 2 and row["delivered_at"] is None
    assert row["lease_id"] is not None


async def test_pre_migration_pending_mail_remains_deliverable(
    auth_db: AuthDatabase, monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with auth_db.service() as service:
        await service.register("reader@example.org", "Example password 1234", "Reader")
    await auth_db.connection.execute(update(AuthMail).values(action_token_id=None))
    delivered = MagicMock()
    monkeypatch.setattr(mail, "deliver_smtp", delivered)
    assert await mail.send_pending_mail(smtp_settings(auth_db), auth_db.factory) == 1
    delivered.assert_called_once()
    row = (await auth_db.connection.execute(select(AuthMail.__table__))).mappings().one()
    assert row["delivered_at"] is not None and row["discarded_at"] is None


def test_smtp_uses_starttls_and_sends_without_logging(monkeypatch: pytest.MonkeyPatch) -> None:
    smtp = MagicMock()
    smtp.__enter__.return_value = smtp
    factory = MagicMock(return_value=smtp)
    monkeypatch.setattr(mail.smtplib, "SMTP", factory)
    settings = Settings(
        smtp_host="smtp.example.org",
        smtp_from="no-reply@example.org",
        smtp_username=None,
        smtp_password=None,
    )
    mail.deliver_smtp(
        settings, {"recipient": "example@example.org", "subject": "Example", "body": "Test body"}
    )
    smtp.starttls.assert_called_once()
    smtp.send_message.assert_called_once()
    assert factory.call_args.kwargs["timeout"] == 20


def test_smtp_tls_checks_certificates_and_authenticates(monkeypatch: pytest.MonkeyPatch) -> None:
    smtp = MagicMock()
    smtp.__enter__.return_value = smtp
    factory = MagicMock(return_value=smtp)
    monkeypatch.setattr(mail.smtplib, "SMTP_SSL", factory)
    settings = Settings(
        smtp_host="smtp.example.org",
        smtp_from="no-reply@example.org",
        smtp_security="tls",
        smtp_port=465,
        smtp_username="test-user",
        smtp_password=SecretStr("test-only-password"),
    )
    mail.deliver_smtp(
        settings, {"recipient": "example@example.org", "subject": "Example", "body": "Test body"}
    )
    assert factory.call_args.kwargs["context"].check_hostname
    smtp.starttls.assert_not_called()
    smtp.login.assert_called_once_with("test-user", "test-only-password")


@pytest.mark.parametrize("fail", [False, True])
async def test_mail_queue_scrubs_delivered_payload_and_keeps_safe_failures(
    auth_db: AuthDatabase, monkeypatch: pytest.MonkeyPatch, fail: bool
) -> None:
    async with auth_db.service() as service:
        await service.register("example@example.org", "Example password 1234", "Example")
    payloads = []

    def fake_delivery(settings: Settings, payload: dict[str, str]) -> None:
        payloads.append(payload)
        if fail:
            raise smtplib.SMTPException("Potentially sensitive SMTP response")

    monkeypatch.setattr(mail, "deliver_smtp", fake_delivery)
    settings = auth_db.settings.model_copy(
        update={"smtp_host": "smtp.example.org", "smtp_from": "no-reply@example.org"}
    )
    sent = await mail.send_pending_mail(settings, auth_db.factory)
    assert sent == (0 if fail else 1)
    assert len(payloads) == 1
    row = (await auth_db.connection.execute(select(AuthMail.__table__))).mappings().one()
    if fail:
        assert row["last_error"] == "SMTPException" and row["payload_ciphertext"] is not None
        assert row["delivered_at"] is None
    else:
        assert row["payload_ciphertext"] is None and row["delivered_at"] is not None


async def test_expired_mail_discarded_without_delivery(
    auth_db: AuthDatabase, monkeypatch: pytest.MonkeyPatch
) -> None:
    from datetime import timedelta

    async with auth_db.service() as service:
        await service.register("example@example.org", "Example password 1234", "Example")
    await auth_db.connection.execute(
        update(AuthMail).values(expires_at=utcnow() - timedelta(seconds=1))
    )
    delivery = MagicMock()
    monkeypatch.setattr(mail, "deliver_smtp", delivery)
    settings = auth_db.settings.model_copy(
        update={"smtp_host": "smtp.example.org", "smtp_from": "no-reply@example.org"}
    )
    assert await mail.send_pending_mail(settings, auth_db.factory) == 0
    delivery.assert_not_called()
    row = (await auth_db.connection.execute(select(AuthMail.__table__))).mappings().one()
    assert row["discarded_at"] is not None and row["payload_ciphertext"] is None
