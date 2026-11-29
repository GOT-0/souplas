"""Real SMTP on loopback; messages and tokens never leave this test process."""

import socketserver
import threading
from collections.abc import Iterator
from datetime import timedelta
from email import policy
from email.parser import BytesParser

import pytest
from pydantic import SecretStr
from sqlalchemy import select

from conftest import AuthDatabase
from souplas.core.config import Settings
from souplas.domains.auth.errors import InvalidActionToken
from souplas.domains.auth.mail import deliver_smtp, send_pending_mail
from souplas.domains.auth.security import utcnow
from souplas.domains.newsletter.errors import NewsletterInvalidToken
from souplas.domains.newsletter.mail import send_newsletter_mail
from souplas.domains.newsletter.subscriptions import SubscriptionService
from souplas.models.newsletter import NewsletterSubscriber


@pytest.fixture
def capture() -> Iterator[tuple[int, list[bytes]]]:
    messages: list[bytes] = []

    class Handler(socketserver.StreamRequestHandler):
        def handle(self) -> None:
            self.connection.settimeout(5)
            self.wfile.write(b"220 local-capture ESMTP\r\n")
            while line := self.rfile.readline():
                command = line.split(b" ", 1)[0].strip().upper()
                if command == b"DATA":
                    self.wfile.write(b"354 End with dot\r\n")
                    body = []
                    while (part := self.rfile.readline()) not in (b".\r\n", b""):
                        body.append(part)
                    messages.append(b"".join(body))
                    self.wfile.write(b"250 Captured\r\n")
                elif command == b"QUIT":
                    self.wfile.write(b"221 Bye\r\n")
                    return
                elif command in (b"EHLO", b"HELO", b"MAIL", b"RCPT", b"RSET"):
                    self.wfile.write(b"250 OK\r\n")
                else:
                    self.wfile.write(b"502 Unsupported\r\n")

    with socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server.server_address[1], messages
        finally:
            server.shutdown()
            thread.join(timeout=5)


def transport_settings(port: int) -> Settings:
    return Settings(
        _env_file=None,
        app_env="test",
        database_url=SecretStr("postgresql+asyncpg://unused"),
        smtp_host="127.0.0.1",
        smtp_port=port,
        smtp_security="none",
        smtp_username=None,
        smtp_password=None,
        smtp_from="souplas@example.org",
    )


def body(raw: bytes) -> str:
    return str(BytesParser(policy=policy.default).parsebytes(raw).get_content())


def test_real_smtp_capture(capture: tuple[int, list[bytes]]) -> None:
    port, messages = capture
    deliver_smtp(
        transport_settings(port),
        {
            "recipient": "reader@example.org",
            "subject": "Vérification SouPlas",
            "body": "Jeton de test local",
            "message_id": "<stable@example.org>",
        },
    )
    assert len(messages) == 1
    assert body(messages[0]).strip() == "Jeton de test local"


async def test_reader_journey_through_real_smtp_and_persistent_queues(
    auth_db: AuthDatabase,
    capture: tuple[int, list[bytes]],
) -> None:
    port, messages = capture
    settings = transport_settings(port).model_copy(
        update={
            "auth_encryption_key": auth_db.settings.auth_encryption_key,
        }
    )
    async with auth_db.service() as auth:
        await auth.register("reader@example.org", "Original password 1234", "Reader")
        assert await send_pending_mail(settings, auth_db.factory) == 1
        verification = body(messages[-1]).splitlines()[1].split("#token=", 1)[1]
        assert "/compte/verification" in body(messages[-1])
        await auth.verify_email(verification)
        with pytest.raises(InvalidActionToken):
            await auth.verify_email(verification)
        await auth.request_action("reader@example.org", "reset_password")
        assert await send_pending_mail(settings, auth_db.factory) == 1
        reset = body(messages[-1]).splitlines()[1].split("#token=", 1)[1]
        assert "/compte/reinitialisation" in body(messages[-1])
        await auth.reset_password(reset, "Replacement password 1234")
        await auth.login("reader@example.org", "Replacement password 1234")
        with pytest.raises(InvalidActionToken):
            await auth.reset_password(reset, "Another password 1234")
        service = SubscriptionService(auth)
        await service.subscribe("reader@example.org", "fr")
        assert await send_newsletter_mail(settings, auth_db.factory) == 1
        confirmation = body(messages[-1]).splitlines()[1].split("#")[1]
        await service.confirm(confirmation)
        with pytest.raises(NewsletterInvalidToken):
            await service.confirm(confirmation)
        assert await send_newsletter_mail(settings, auth_db.factory) == 1
        unsubscribe = body(messages[-1]).strip().split("#")[-1]
        # No principal/session is required; repeated unsubscribe remains harmless.
        await service.unsubscribe(unsubscribe)
        await service.unsubscribe(unsubscribe)
    assert await auth_db.connection.scalar(select(NewsletterSubscriber.status)) == "unsubscribed"
    assert len(messages) == 4


async def test_reset_expiry_and_replacement_are_enforced(auth_db: AuthDatabase) -> None:
    async with auth_db.service() as auth:
        await auth.register("reader@example.org", "Original password 1234", "Reader")
        await auth.verify_email(await auth_db.latest_token())
        await auth.request_action("reader@example.org", "reset_password")
        old = await auth_db.latest_token()
        await auth.request_action("reader@example.org", "reset_password")
        fresh = await auth_db.latest_token()
        with pytest.raises(InvalidActionToken):
            await auth.reset_password(old, "Replacement password 1234")
        now = utcnow() + timedelta(minutes=31)
        auth.clock = lambda: now
        with pytest.raises(InvalidActionToken):
            await auth.reset_password(fresh, "Replacement password 1234")
