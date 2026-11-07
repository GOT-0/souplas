import asyncio
import json
import smtplib
import ssl
from datetime import timedelta
from email.message import EmailMessage
from typing import cast

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from souplas.core.config import Settings, get_settings
from souplas.db.session import AsyncSessionFactory
from souplas.domains.auth.errors import AuthConfigurationError
from souplas.domains.auth.security import decrypt, utcnow
from souplas.models.auth import AuthMail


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
            settings.smtp_host, settings.smtp_port, timeout=20, context=context
        )
    else:
        connection = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20)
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
) -> int:
    settings = settings or get_settings()
    if not settings.smtp_host or not settings.smtp_from:
        return 0
    factory = factory or AsyncSessionFactory
    sent = 0
    for _ in range(limit):
        now = utcnow()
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
                    or_(AuthMail.locked_until.is_(None), AuthMail.locked_until <= now),
                )
                .order_by(AuthMail.created_at)
                .with_for_update(skip_locked=True)
                .limit(1)
            )
            if mail is None:
                break
            mail.locked_until, mail.attempts = now + timedelta(minutes=2), mail.attempts + 1
            mail_id, ciphertext = mail.id, mail.payload_ciphertext
        # SMTP runs outside the transaction; leases allow retries after a crash.
        error = None
        try:
            if ciphertext is None:
                raise AuthConfigurationError()
            payload = cast(dict[str, str], json.loads(decrypt(settings, ciphertext)))
            await asyncio.to_thread(deliver_smtp, settings, payload)
        except Exception as exc:
            # Persist only an exception class, never SMTP responses or credentials.
            error = type(exc).__name__[:100]
        async with factory() as session, session.begin():
            mail = await session.get(AuthMail, mail_id, with_for_update=True)
            if mail is not None:
                if error is None:
                    mail.delivered_at, mail.payload_ciphertext, mail.last_error = (
                        utcnow(),
                        None,
                        None,
                    )
                    sent += 1
                else:
                    mail.last_error = error
                    if mail.attempts >= 5:
                        mail.discarded_at, mail.payload_ciphertext = utcnow(), None
    return sent
