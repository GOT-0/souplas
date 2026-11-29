import asyncio
import json
import smtplib
import ssl
import uuid
from collections.abc import Callable
from datetime import datetime, timedelta
from email.message import EmailMessage
from typing import cast

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from souplas.core.config import Settings, get_settings
from souplas.db.session import AsyncSessionFactory
from souplas.domains.auth.errors import AuthConfigurationError
from souplas.domains.auth.security import decrypt, utcnow
from souplas.models.auth import AuthActionToken, AuthMail


def deliver_smtp(settings: Settings, payload: dict[str, str]) -> None:
    if not settings.smtp_host or not settings.smtp_from:
        raise AuthConfigurationError()
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = (
        str(settings.smtp_from),
        payload["recipient"],
        payload["subject"],
    )
    message.set_content(payload["body"])
    if "message_id" in payload:
        message["Message-ID"] = payload["message_id"]
    context = ssl.create_default_context()
    if settings.smtp_security == "tls":
        connection: smtplib.SMTP = smtplib.SMTP_SSL(
            settings.smtp_host,
            settings.smtp_port,
            timeout=settings.smtp_timeout_seconds,
            context=context,
        )
    else:
        connection = smtplib.SMTP(
            settings.smtp_host, settings.smtp_port, timeout=settings.smtp_timeout_seconds
        )
    with connection:
        if settings.smtp_security == "starttls":
            connection.starttls(context=context)
        if settings.smtp_username:
            if settings.smtp_password is None:
                raise AuthConfigurationError()
            connection.login(settings.smtp_username, settings.smtp_password.get_secret_value())
        connection.send_message(message)


async def send_pending_mail(
    settings: Settings | None = None,
    factory: async_sessionmaker[AsyncSession] | None = None,
    limit: int = 20,
    clock: Callable[[], datetime] = utcnow,
) -> int:
    settings = settings or get_settings()
    if not settings.smtp_host or not settings.smtp_from:
        return 0
    factory = factory or AsyncSessionFactory
    sent = 0
    for _ in range(limit):
        now = clock()
        async with factory() as session, session.begin():
            await session.execute(
                update(AuthMail)
                .where(
                    AuthMail.expires_at <= now,
                    AuthMail.delivered_at.is_(None),
                    AuthMail.discarded_at.is_(None),
                )
                .values(discarded_at=now, payload_ciphertext=None, last_error="expired")
            )
            mail = await session.scalar(
                select(AuthMail)
                .where(
                    AuthMail.delivered_at.is_(None),
                    AuthMail.discarded_at.is_(None),
                    AuthMail.expires_at > now,
                    AuthMail.next_attempt_at <= now,
                    or_(AuthMail.locked_until.is_(None), AuthMail.locked_until <= now),
                )
                .order_by(AuthMail.created_at)
                .with_for_update(skip_locked=True)
                .limit(1)
            )
            if mail is None:
                break
            action = (
                await session.get(AuthActionToken, mail.action_token_id)
                if mail.action_token_id is not None
                else None
            )
            if mail.action_token_id is not None and (
                action is None or action.used_at is not None or action.expires_at <= now
            ):
                mail.discarded_at, mail.payload_ciphertext = now, None
                mail.last_error = "action_obsolete"
                mail.locked_until, mail.lease_id = None, None
                continue
            if mail.attempts >= settings.mail_max_attempts:
                mail.discarded_at, mail.payload_ciphertext = now, None
                mail.last_error = "attempt_limit"
                mail.locked_until, mail.lease_id = None, None
                continue
            lease = uuid.uuid4()
            mail.lease_id, mail.locked_until = lease, now + timedelta(minutes=2)
            mail.attempts += 1
            mail_id, ciphertext = mail.id, mail.payload_ciphertext
        # SMTP runs outside the transaction; leases allow retries after a crash.
        error = None
        try:
            if ciphertext is None:
                raise AuthConfigurationError()
            payload = cast(dict[str, str], json.loads(decrypt(settings, ciphertext)))
            domain = str(settings.smtp_from).rsplit("@", 1)[-1]
            payload["message_id"] = f"<{mail_id}@{domain}>"
            await asyncio.to_thread(deliver_smtp, settings, payload)
        except Exception as exc:
            # Persist only an exception class, never SMTP responses or credentials.
            error = type(exc).__name__[:100]
        async with factory() as session, session.begin():
            mail = await session.get(AuthMail, mail_id, with_for_update=True)
            if (
                mail is not None
                and mail.lease_id == lease
                and mail.delivered_at is None
                and mail.discarded_at is None
            ):
                mail.lease_id, mail.locked_until = None, None
                if error is None:
                    mail.delivered_at, mail.payload_ciphertext, mail.last_error = (
                        clock(),
                        None,
                        None,
                    )
                    sent += 1
                else:
                    mail.last_error = error
                    if mail.attempts >= settings.mail_max_attempts:
                        mail.discarded_at, mail.payload_ciphertext = clock(), None
                    else:
                        mail.next_attempt_at = clock() + timedelta(
                            seconds=settings.mail_retry_seconds * 2 ** (mail.attempts - 1)
                        )
    return sent
