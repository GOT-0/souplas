# SouPlas API

Backend FastAPI de la plateforme editoriale SouPlas.

## Prerequis

- Python 3.12
- uv
- PostgreSQL 17 ou Docker Desktop
- VS Code

## Demarrage local

Dans PowerShell :

```powershell
Copy-Item .env.example .env
# Remplacer change-me dans POSTGRES_PASSWORD et dans les deux URL de .env.
uv sync
docker compose up -d db
uv run alembic upgrade head
uv run alembic current
uv run alembic check
uv run uvicorn souplas.main:app --reload
```

Pour lancer toute la pile dans Docker, y compris la migration :

```powershell
docker compose up --build
```

Documentation interactive : <http://127.0.0.1:8000/docs>

La base Docker est publiee uniquement sur `127.0.0.1:5433` afin de cohabiter
avec une installation PostgreSQL Windows sur le port 5432. `DATABASE_URL`
est utilisee depuis Windows ; `DATABASE_URL_DOCKER` utilise `db:5432` dans
les services Docker. Les mots de passe dans les URL doivent etre encodes
pour une URL (par exemple `%40` pour `@`). `POSTGRES_PASSWORD` contient la
valeur non encodee. Ne pas partager ni versionner `.env`.

Pour un projet deja configure, conserver `.env` plutot que le recopier.
Les variables du terminal ont priorite sur `.env`. Pour utiliser celles
du fichier dans PowerShell, retirer les surcharges eventuelles :

```powershell
Remove-Item Env:DATABASE_URL, Env:DATABASE_URL_DOCKER, Env:POSTGRES_PASSWORD, Env:POSTGRES_PORT -ErrorAction SilentlyContinue
```

Un volume PostgreSQL conserve les identifiants de sa premiere initialisation :
modifier `POSTGRES_PASSWORD` ne change pas le mot de passe deja en base.
Conserver les identifiants existants pour ce volume. Ne pas supprimer le volume
pour resoudre une erreur de connexion.

## Verification

```powershell
uv run ruff check .
uv run mypy src
uv run pytest
docker compose exec db psql -U souplas -d souplas -c "\dt"
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health/ready
uv run python scripts/diagnose_database.py
```

Les tests PostgreSQL verifient le schema migre, l'unicite des emails sans
distinction de casse, les cles etrangeres et l'historique des attributions de
roles. Leurs insertions sont annulees en fin de test. Pour les executer
contre la base configuree dans `DATABASE_URL` :

```powershell
$env:SOUPLAS_TEST_DATABASE = "1"
uv run pytest
Remove-Item Env:SOUPLAS_TEST_DATABASE
```

## Organisation

```text
src/souplas/
  api/       Routes HTTP
  core/      Configuration et securite
  db/        Connexion et conventions SQLAlchemy
  models/    Modeles de donnees
  schemas/   Contrats Pydantic
migrations/  Versions Alembic
tests/       Tests automatises
```

La premiere migration couvre uniquement les utilisateurs, profils, roles et permissions.
Les domaines editoriaux seront ajoutes par migrations successives.
