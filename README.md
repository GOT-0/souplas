# SouPlas API

Backend FastAPI de la plateforme editoriale SouPlas.

Pour comprendre le projet avant de poursuivre son developpement, commencer par
le [parcours guide de lecture du code](docs/apprentissage/README.md) : architecture,
connexion PostgreSQL, lectures detaillees, domaines, exercices et index des fichiers.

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
uv run python scripts/configure_auth.py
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

Pour les emails lecteur, le worker SMTP et la boite de capture locale Mailpit,
voir [Emails transactionnels](docs/EMAILS_TRANSACTIONNELS.md).

Le site public se trouve dans `web/` : accueil multilingue, lecture des
articles publies, medias, commentaires approuves, reponses et signalements.
Le bouton « Connexion » du menu ouvre `/compte/connexion`. La lecture des
commentaires reste libre sous les articles publies.
Les comptes lecteurs suivent leurs commentaires dans `/compte/commentaires`. Voir
[pages publiques](docs/PAGES_PUBLIQUES.md) pour les routes et son demarrage.
Les administrateurs suivent les abonnements newsletter dans
`/redaction/administration/abonnements`.
La rédaction prépare et suit les campagnes dans `/redaction/newsletter` ; seul
un administrateur indépendant peut les mettre en file pour le worker SMTP.
Le `super_admin` peut valider sa propre campagne, avec une trace d'audit.
Les annonces et leur validation se gèrent dans
`/redaction/publicite` ; les mesures par jour sont dans
`/redaction/administration/statistiques`.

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

Le catalogue des roles et permissions est initialise par `0002_rbac_catalog`.
Le controle des droits et les operations transactionnelles d'attribution et de
revocation sont documentes dans [docs/RBAC.md](docs/RBAC.md).

L'authentification est ajoutee par `0003_authentication`. Pour creer le premier
administrateur avec une saisie masquee, executer `uv run python -m souplas.cli create-admin`.
Pour promouvoir cet administrateur existant au role `super_admin` apres les migrations
`0016_super_admin` et `0017_super_admin_reviews`, executer
`uv run python -m souplas.cli promote-super-admin`.
Configurer les parametres `SMTP_*` dans `.env` pour les emails de verification
facultative et de reinitialisation. Les parcours et les routes protegees sont decrits
dans [docs/AUTHENTICATION.md](docs/AUTHENTICATION.md).

Le module reporters et rapports est ajoute par `0004_reporters_reports` : sujets,
affectations, sources, versions et journal proteges par RBAC. Le parcours
et les routes `/api/v1/reporting` sont decrits dans [docs/REPORTING.md](docs/REPORTING.md).

Les publications multilingues et leurs revisions sont ajoutees par
`0005_publications_revisions`. Les brouillons fr/ht/en, leurs slugs, l'historique
et la restauration sont accessibles via `/api/v1/editorial` avec RBAC.
Voir [docs/EDITORIAL.md](docs/EDITORIAL.md).

`0006_editorial_workflow` ajoute la soumission, la relecture independante
(ou personnelle et auditee pour `super_admin`), l'approbation, la mise en ligne,
la reouverture et le retrait. Les articles en
ligne sont consultables sans session via `/api/v1/publications`, a partir de
l'instantane approuve uniquement. L'historique et les brouillons restent prives.
`0007_media` ajoute une bibliotheque privee JPEG/PNG/WebP, les credits, les textes
alternatifs et les associations historisees aux articles. Les images ne deviennent
publiques via un article publie ou une annonce active dans son calendrier. Configuration du stockage et
routes : [docs/MEDIA.md](docs/MEDIA.md).
`0008_community` ajoute les commentaires avec moderation avant publication,
les reponses, les signalements et un audit conserve. Les routes publiques et
privees sous `/api/v1/community` sont decrites dans
[docs/COMMUNITY.md](docs/COMMUNITY.md).
`0009_newsletter` ajoute les abonnements confirmes par email, le desabonnement,
les campagnes par langue et la file SMTP chiffree. Les campagnes ne reprennent
que des articles publies et leur envoi exige une validation independante, sauf pour
le role `super_admin`, dont la validation personnelle est auditee.
Configuration, processus d'envoi et routes : [docs/NEWSLETTER.md](docs/NEWSLETTER.md).
`0010_operations` ajoute les annonces programmees, les compteurs de vues,
impressions et clics ainsi que la consultation unifiee des historiques.
Les permissions, limites de mesure et routes sont decrites dans
[docs/OPERATIONS.md](docs/OPERATIONS.md).
Le socle API des neuf etapes est implemente. L'interface web, la recherche,
le SEO et la mise en production restent a construire.
