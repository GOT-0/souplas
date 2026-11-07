import smtplib
from unittest.mock import MagicMock

import pytest
from pydantic import SecretStr
from sqlalchemy import select, update

from conftest import AuthDatabase
from souplas.core.config import Settings
from souplas.domains.auth import mail
from souplas.domains.auth.security import utcnow
from souplas.models.auth import AuthMail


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
