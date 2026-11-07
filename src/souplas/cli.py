import argparse
import asyncio
import getpass
import sys

from pydantic import SecretStr, ValidationError

from souplas.core.config import get_settings
from souplas.db.session import AsyncSessionFactory, engine
from souplas.domains.analytics.service import AnalyticsService
from souplas.domains.auth.errors import AuthError
from souplas.domains.auth.mail import send_pending_mail
from souplas.domains.auth.service import AuthService
from souplas.domains.newsletter.mail import send_newsletter_mail
from souplas.schemas.auth import RegisterInput


async def bootstrap(data: RegisterInput) -> None:
    try:
        async with AsyncSessionFactory() as session:
            await AuthService(session, get_settings()).bootstrap_admin(
                str(data.email), data.password.get_secret_value(), data.display_name
            )
        print("Administrateur cree. Configurer la MFA a la premiere connexion.")
    except AuthError as exc:
        raise SystemExit(exc.message) from None
    finally:
        await engine.dispose()


async def deliver(newsletter: bool = False, limit: int = 20) -> None:
    settings = get_settings()
    if not settings.smtp_host or not settings.smtp_from:
        raise SystemExit("Configurer SMTP_HOST et SMTP_FROM dans .env.")
    try:
        count = (
            await send_newsletter_mail(settings, limit=limit)
            if newsletter
            else await send_pending_mail(settings, limit=limit)
        )
        print(f"Emails envoyes : {count}.")
    finally:
        await engine.dispose()


async def purge_analytics() -> None:
    try:
        async with AsyncSessionFactory() as session:
            count = await AnalyticsService(AuthService(session, get_settings())).purge_expired()
        print(f"Recus expires supprimes : {count}. Compteurs conserves.")
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description="Operations locales SouPlas")
    parser.add_argument(
        "command", choices=["create-admin", "send-mail", "send-newsletter", "purge-analytics"]
    )
    parser.add_argument("--limit", type=int, default=20)
    args = parser.parse_args()
    if not 1 <= args.limit <= 1000:
        parser.error("--limit doit etre compris entre 1 et 1000.")
    if args.command == "purge-analytics":
        asyncio.run(purge_analytics())
        return
    if args.command in ("send-mail", "send-newsletter"):
        asyncio.run(deliver(newsletter=args.command == "send-newsletter", limit=args.limit))
        return
    if not sys.stdin.isatty():
        raise SystemExit("Utiliser un terminal interactif pour la saisie masquee.")
    email = input("Email du premier administrateur : ")
    display_name = input("Nom affiche : ")
    password = getpass.getpass("Mot de passe (12 a 128 caracteres) : ")
    confirmation = getpass.getpass("Confirmation : ")
    if password != confirmation:
        raise SystemExit("Les mots de passe ne correspondent pas.")
    try:
        data = RegisterInput(email=email, display_name=display_name, password=SecretStr(password))
    except ValidationError:
        raise SystemExit("Email, nom ou longueur du mot de passe invalide.") from None
    asyncio.run(bootstrap(data))


if __name__ == "__main__":
    main()
