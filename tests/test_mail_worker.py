import asyncio
from unittest.mock import AsyncMock

import pytest

from souplas import mail_worker
from souplas.core.config import Settings


async def test_once_drains_both_queues(monkeypatch: pytest.MonkeyPatch) -> None:
    auth, newsletter = AsyncMock(return_value=1), AsyncMock(return_value=2)
    monkeypatch.setattr(mail_worker, "send_pending_mail", auth)
    monkeypatch.setattr(mail_worker, "send_newsletter_mail", newsletter)
    settings = Settings(smtp_host="localhost", smtp_from="test@example.org")
    await mail_worker.run_worker(settings, limit=3, once=True)
    auth.assert_awaited_once_with(settings, limit=3)
    newsletter.assert_awaited_once_with(settings, limit=3)


async def test_worker_survives_queue_outage_and_logs_no_secret(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    auth = AsyncMock(side_effect=[RuntimeError("secret-database-token"), 1])
    newsletter = AsyncMock(return_value=0)
    sleep = AsyncMock(side_effect=[None, asyncio.CancelledError])
    monkeypatch.setattr(mail_worker, "send_pending_mail", auth)
    monkeypatch.setattr(mail_worker, "send_newsletter_mail", newsletter)
    monkeypatch.setattr(mail_worker.asyncio, "sleep", sleep)
    with pytest.raises(asyncio.CancelledError):
        await mail_worker.run_worker(Settings(smtp_host="localhost", smtp_from="test@example.org"))
    assert auth.await_count == newsletter.await_count == 2
    assert "secret-database-token" not in capsys.readouterr().out


async def test_worker_refuses_unconfigured_transport() -> None:
    with pytest.raises(SystemExit, match="SMTP_HOST"):
        await mail_worker.run_worker(Settings(smtp_host=None, smtp_from=None), once=True)
