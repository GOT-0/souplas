# 1. La carte du projet

SouPlas est actuellement un backend editorial. Il expose une API HTTP : un
programme peut envoyer une demande et recevoir des donnees JSON. Swagger,
accessible sur `/docs` quand le serveur tourne, permet deja d'explorer cette
API. Les interfaces publique et administrative completes restent a construire.

## Les outils et leurs responsabilites

| Outil | Son travail dans ce projet | Fichier ou emplacement |
|---|---|---|
| Python | Execute le programme | `src/souplas` |
| uv | Gere l'environnement et lance les commandes | `pyproject.toml`, `uv.lock`, `.venv` |
| Uvicorn | Ecoute le port HTTP et transmet les demandes a l'application ASGI | Commande de lancement |
| FastAPI | Choisit une route, prepare ses dependances et produit la reponse | `main.py`, `api` |
| Pydantic | Valide les donnees HTTP et la configuration | `schemas`, `core/config.py` |
| SQLAlchemy | Relie les objets Python aux tables et prepare les requetes SQL | `models`, `db`, `domains` |
| asyncpg | Transporte les commandes PostgreSQL pour SQLAlchemy | Pilote choisi dans `DATABASE_URL` |
| PostgreSQL | Conserve les lignes et impose les contraintes SQL | Service Docker `db` |
| Alembic | Applique les versions successives de la structure SQL | `migrations` |
| Docker Compose | Lance les services et leur reseau, expose les ports, conserve le volume | `compose.yaml` |
| Ruff, Mypy, Pytest | Verifient respectivement le code, les types et les comportements | `pyproject.toml`, `tests` |

## Le trajet d'une demande

```mermaid
flowchart LR
    A[Client : Swagger ou interface future] --> B[Uvicorn : port 8000]
    B --> C[FastAPI : route et dependances]
    C --> D[Pydantic : donnees HTTP]
    D --> E[Service du domaine : regles et permissions]
    E --> F[Session SQLAlchemy]
    F --> G[asyncpg]
    G --> H[PostgreSQL : tables et contraintes]
    H --> F
    F --> E
    E --> I[Schema de reponse puis JSON]
    I --> A
```

Ce schema montre les responsabilites, sans fixer un ordre universel entre
validation du corps et resolution des dependances : FastAPI orchestre les deux
avant d'appeler la fonction de route. Certaines demandes, comme `/health/live`,
n'ont aucune lecture SQL. La route de sante `/health/ready` fait directement
un petit controle d'infrastructure ; les regles metier se trouvent dans les domaines.

## Les dossiers a reconnaitre

```text
SouPlas/
  AGENTS.md                 Regles de developpement du projet
  README.md                 Installation, lancement et verifications
  compose.yaml              PostgreSQL et services Docker
  Dockerfile                Fabrication de l'image du backend
  pyproject.toml            Dependances et configuration des outils
  uv.lock                   Versions resolues des dependances
  alembic.ini               Configuration de l'outil de migration
  .env                      Configuration locale privee
  .env.example              Exemple de parametres sans secrets reels
  src/souplas/
    main.py                 Assemble l'application FastAPI
    cli.py                  Operations locales de l'administrateur
    core/config.py          Lit et valide la configuration
    api/router.py           Assemble les groupes de routes
    api/dependencies.py     Fournit sessions, services et utilisateur courant
    api/errors.py           Traduit les erreurs en reponses HTTP
    api/routes/             Points d'entree HTTP
    schemas/                Donnees d'entree et de sortie Pydantic
    domains/                Regles et operations de chaque domaine
    models/                 Description SQLAlchemy des tables
    db/                     Base des modeles, moteur et sessions
  migrations/               Historique executable des changements SQL
  scripts/                  Configuration et diagnostic locaux
  tests/                    Exemples verifies des comportements
  docs/                     Documentation des modules
  var/media/                Stockage des images, selon la configuration
  .venv/                    Bibliotheques installees et interpreteur du projet
```

Les fichiers `__init__.py` definissent les paquets Python. Beaucoup sont vides.
Celui de `models` importe les classes et enregistre aussi les index utilises pour
l'audit. `.venv` contient notamment du code de bibliotheques externes : commencez
votre lecture par les fichiers de SouPlas dans `src`.

## Retrouver une fonctionnalite

| Besoin | Point de depart | Ou poursuivre |
|---|---|---|
| Ajouter ou comprendre un parametre | `core/config.py` | `.env.example`, `compose.yaml` |
| Trouver l'URL d'une action | `api/router.py`, puis `api/routes/<domaine>.py` | Decorateur `@router...` |
| Comprendre ce que le client peut envoyer | `schemas/<domaine>.py` | Classe du parametre `body` |
| Comprendre une permission ou un statut | `domains/<domaine>` | Methode appelee par la route |
| Identifier la table modifiee | `models/<domaine>.py` | `__tablename__`, colonnes et contraintes |
| Comprendre comment la table a ete creee | `migrations/versions` | `op.create_table`, `op.execute` |
| Verifier un cas d'erreur ou une regle | `tests/test_<domaine>...` | `assert`, `pytest.raises` |

Un meme mot peut designer trois choses differentes. Par exemple,
`AdvertisementContent` est un schema d'entree HTTP, `AdvertisingService` prend
les decisions, et `Advertisement` represente une ligne SQL de campagne.
Les noms proches indiquent le meme domaine, mais ces classes ont des roles distincts.

## Relier le fichier a l'URL

Dans `main.py`, `include_router(..., prefix=settings.api_v1_prefix)` ajoute
`/api/v1`. Dans `api/router.py`, le groupe sante ajoute `/health`. Dans
`api/routes/health.py`, le decorateur ajoute `/ready`.

```text
/api/v1 + /health + /ready = /api/v1/health/ready
```

La commande `uv run uvicorn souplas.main:app --host 127.0.0.1 --port 8000`
demande a Uvicorn d'importer `souplas.main` et d'utiliser l'objet `app`.
La derniere ligne de `main.py`, `app = create_app()`, construit cet objet.
Les routes sont enregistrees au demarrage ; leurs fonctions sont executees
quand les requetes correspondantes arrivent.

Exercice : retrouvez de la meme facon l'URL de `AdvertisingService.create`.
Correction : POST `/api/v1/advertising/campaigns`.
