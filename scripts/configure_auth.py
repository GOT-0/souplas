"""Create the local encryption key once, without displaying it."""

from pathlib import Path

from cryptography.fernet import Fernet
from dotenv import dotenv_values


def main() -> None:
    path = Path(".env")
    if not path.is_file():
        raise SystemExit("Configurer .env avant l'authentification.")
    existing = dotenv_values(path).get("AUTH_ENCRYPTION_KEY")
    if existing:
        try:
            Fernet(existing.encode("ascii"))
        except (ValueError, UnicodeError):
            raise SystemExit(
                "Cle d'authentification invalide ; aucune modification effectuee."
            ) from None
        print("Cle d'authentification existante conservee.")
        return
    lines = [
        line
        for line in path.read_text(encoding="utf-8").splitlines()
        if not line.startswith("AUTH_ENCRYPTION_KEY=")
    ]
    lines.append("AUTH_ENCRYPTION_KEY=" + Fernet.generate_key().decode("ascii"))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("Cle d'authentification creee dans .env sans affichage. Conserver cette cle.")


if __name__ == "__main__":
    main()
