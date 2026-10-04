# SouPlas - instructions de developpement

## Architecture

- FastAPI avec Python 3.12.
- SQLAlchemy 2 asynchrone et PostgreSQL.
- Alembic pour toutes les modifications de schema.
- Pydantic pour les entrees et sorties HTTP.
- Organisation par domaines, sans logique metier dans les routes.

## Regles

- Ne jamais stocker un mot de passe ou un jeton en clair.
- Ne jamais contourner les permissions RBAC.
- Conserver les revisions editoriales et les traces d'audit.
- Ajouter un test pour chaque comportement metier.
- Utiliser des transactions pour les changements de statut.
- Ne pas ajouter une table sans migration Alembic.
- Executer `uv run ruff check .`, `uv run mypy src` et `uv run pytest` avant validation.

## Ordre du MVP

1. Identites et RBAC.
2. Authentification.
3. Reporters et rapports.
4. Publications multilingues et revisions.
5. Validation editoriale.
6. Medias.
7. Commentaires et moderation.
8. Newsletter.
9. Publicite, statistiques et audit.

