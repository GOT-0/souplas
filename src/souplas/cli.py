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
from souplas.mail_worker import run_worker
from souplas.schemas.auth import RegisterInput


async def bootstrap(data: RegisterInput) -> None:
    try:
        async with AsyncSessionFactory() as session:
            await AuthService(session, get_settings()).bootstrap_admin(
                str(data.email), data.password.get_secret_value(), data.display_name
            )
        print("Administrateur cree. Connectez-vous avec votre email et votre mot de passe.")
    except AuthError as exc:
        raise SystemExit(exc.message) from None
    finally:
        await engine.dispose()


async def promote_super_admin(email: str, password: str) -> None:
    try:
        async with AsyncSessionFactory() as session:
            await AuthService(session, get_settings()).bootstrap_super_admin(email, password)
        print("Role super_admin attribue au compte administrateur existant.")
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


async def work_mail(limit: int, interval: float, once: bool) -> None:
    try:
        await run_worker(get_settings(), limit=limit, interval=interval, once=once)
    except Exception as exc:
        raise SystemExit(f"Worker indisponible ({type(exc).__name__}).") from None
    finally:
        await engine.dispose()


def admin_registration(*, single_prompt: bool = False) -> RegisterInput:
    email = input("Email du premier administrateur : ")
    display_name = input("Nom affiche : ")
    password = getpass.getpass("Mot de passe (12 a 128 caracteres) : ")
    if not single_prompt:
        confirmation = getpass.getpass("Confirmation : ")
        if password != confirmation:
            raise SystemExit("Les mots de passe ne correspondent pas.")
    try:
        return RegisterInput(email=email, display_name=display_name, password=SecretStr(password))
    except ValidationError:
        raise SystemExit("Email, nom ou longueur du mot de passe invalide.") from None


def main() -> None:
    parser = argparse.ArgumentParser(description="Operations locales SouPlas")
    parser.add_argument(
        "command",
        choices=[
            "create-admin",
            "promote-super-admin",
            "send-mail",
            "send-newsletter",
            "mail-worker",
            "purge-analytics",
        ],
    )
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--interval", type=float, default=5)
    parser.add_argument("--once", action="store_true")
    parser.add_argument(
        "--single-prompt",
        action="store_true",
        help="Saisir une seule fois le mot de passe masque du premier administrateur",
    )
    args = parser.parse_args()
    if not 1 <= args.limit <= 1000:
        parser.error("--limit doit etre compris entre 1 et 1000.")
    if not 1 <= args.interval <= 300:
        parser.error("--interval doit etre compris entre 1 et 300 secondes.")
    if args.single_prompt and args.command != "create-admin":
        parser.error("--single-prompt est reserve a create-admin.")
    if args.command == "mail-worker":
        try:
            asyncio.run(work_mail(args.limit, args.interval, args.once))
        except KeyboardInterrupt:
            pass
        return
    if args.command == "purge-analytics":
        asyncio.run(purge_analytics())
        return
    if args.command in ("send-mail", "send-newsletter"):
        asyncio.run(deliver(newsletter=args.command == "send-newsletter", limit=args.limit))
        return
    if not sys.stdin.isatty():
        raise SystemExit("Utiliser un terminal interactif pour la saisie masquee.")
    if args.command == "promote-super-admin":
        email = input("Email du compte administrateur existant : ").strip()
        password = getpass.getpass("Mot de passe actuel : ")
        asyncio.run(promote_super_admin(email, password))
        return
    asyncio.run(bootstrap(admin_registration(single_prompt=args.single_prompt)))


if __name__ == "__main__":
    main()
