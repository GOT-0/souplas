"""Process both persistent outboxes, including retries after an API/worker restart."""

import asyncio

from souplas.core.config import Settings
from souplas.domains.auth.mail import send_pending_mail
from souplas.domains.newsletter.mail import send_newsletter_mail


async def run_worker(
    settings: Settings, *, limit: int = 20, interval: float = 5, once: bool = False
) -> None:
    if not settings.smtp_host or not settings.smtp_from:
        raise SystemExit("Configurer SMTP_HOST et SMTP_FROM avant de demarrer le worker.")
    while True:
        for name, sender in (("auth", send_pending_mail), ("newsletter", send_newsletter_mail)):
            try:
                count = await sender(settings, limit=limit)
                if count or once:
                    print(f"File {name} : {count} email(s) envoye(s).", flush=True)
            except Exception as exc:
                # Do not print exception messages/tracebacks: DB/SMTP may include secrets.
                print(f"File {name} : indisponible ({type(exc).__name__}).", flush=True)
                if once:
                    raise SystemExit(1) from None
        if once:
            return
        await asyncio.sleep(interval)
