# 7. Atelier : observer, expliquer, verifier

Commencez par des lectures et des demandes GET. Les exercices de creation,
modification et suppression peuvent se comprendre dans les tests existants,
qui sont prevus pour des donnees temporaires. Les commandes d'envoi d'emails
ou de creation du premier administrateur correspondent a des operations reelles.

## Naviguer dans VS Code

Ouvrez le dossier racine de SouPlas, celui qui contient `AGENTS.md`.

| Action | Raccourci Windows | Utilisation |
|---|---|---|
| Trouver un fichier | `Ctrl+P` | Saisir `domains/editorial/public.py` |
| Chercher un nom dans le projet | `Ctrl+Shift+F` | Chercher `published_version` |
| Chercher dans le fichier | `Ctrl+F` | Chercher `async def publish` |
| Atteindre une ligne | `Ctrl+G` | Utiliser le numero de l'index |
| Aller a une definition | `F12` | Sur `get_db_session`, si le support Python est configure |
| Trouver les references | `Shift+F12` | Retrouver les appels d'une methode avec le support Python |
| Ouvrir l'apercu Markdown | `Ctrl+Shift+V` | Lire les guides a cote du code |

Si la navigation Python ne fonctionne pas, choisissez l'interpreteur du projet
`.venv/Scripts/python.exe` dans VS Code. Les liens vers les fichiers et la
recherche de texte restent utilisables independamment de cette navigation.
Les diagrammes Mermaid demandent un lecteur Markdown qui les rend ; les
explications et les chemins restent lisibles sans leur rendu.

## Exercice A : observer le serveur

Si FastAPI tourne deja, ouvrez `http://127.0.0.1:8000/docs`.
Sinon, dans un terminal du dossier du projet :

```powershell
docker compose up -d db
uv run uvicorn souplas.main:app --host 127.0.0.1 --port 8000
```

Le terminal Uvicorn reste occupe par le serveur ; utilisez un deuxieme terminal
pour les lectures suivantes. Docker Desktop doit etre demarre pour les commandes
Compose. Conservez la configuration `.env` existante.

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health/live
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health/ready
Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/publications?language=fr'
Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/advertising/placements/homepage?language=fr'
```

Attendu : les deux controles de sante repondent `ok` si la base est joignable.
Les listes publiques peuvent etre vides lorsque rien n'est publie ou visible.
Dans Swagger, examinez d'abord le schema d'une route et ses reponses. Une
commande « Try it out » sur un POST peut modifier les donnees : pour la premiere
seance, restez sur ces lectures publiques.

## Exercice B : observer PostgreSQL

```powershell
docker compose ps
docker compose exec db psql -U souplas -d souplas
```

Une fois dans psql, et non dans PowerShell :

```sql
\conninfo
\dt
\d users
\d user_profiles
\d editorial_publications
\d advertising_campaigns
SELECT version_num FROM alembic_version;
SELECT count(*) FROM editorial_publications;
\q
```

Les commandes `\...` appartiennent a psql. `\dt` liste les tables,
`\d` decrit les colonnes et contraintes, et `\q` quitte le client.
La revision attendue pour ce parcours est `0010_operations`.
Le nombre de publications depend de vos donnees ; un resultat zero ne signifie
pas que la migration a echoue. Comparez les colonnes de `\d users` a la classe
`User` et a son entree dans le dictionnaire.

Ces lectures restent limitees a la structure et aux comptes de lignes. Il
n'est pas necessaire de recuperer les hachages, les contenus chiffres ou les
coordonnees des utilisateurs pour apprendre a lire les relations.

## Exercice C : parcourir un test

Ouvrez `tests/test_health.py`, puis `tests/conftest.py` et `tests/test_operations.py`.

Un test suit souvent trois moments : preparer les donnees, appeler l'operation,
puis verifier son resultat avec `assert` ou `pytest.raises`. Les fonctions
marquees `@pytest.fixture` fournissent des objets et peuvent executer un
nettoyage apres `yield`. `@pytest.mark.parametrize` rejoue un scenario avec
plusieurs valeurs ; un nom de fonction peut donc compter pour plusieurs tests.

Les tests de sante remplacent la session par un `AsyncMock` pour simuler la
disponibilite ou la panne sans arreter PostgreSQL. Les tests HTTP utilisent
`ASGITransport` pour appeler l'application dans le processus de test.
Ces appels ne necessitent pas un serveur Uvicorn ecoute sur le port 8000.

Les tests metier utilisant `auth_db` migrent un schema temporaire, emploient
la connexion de test et annulent la transaction externe a la fin. Des savepoints
permettent aux services de terminer leurs transactions sans conserver les
donnees de l'exercice. Certains tests RBAC et de structure utilisent la base
migree avec des ecritures annulees ; lisez leur fixture `connection`.

Pour commencer, ce petit test ne depend pas d'un PostgreSQL reel :

```powershell
uv run pytest tests/test_health.py -v
```

Pour les tests metier PostgreSQL, le serveur du projet doit etre joignable et
la structure publique migree. Dans un terminal du dossier SouPlas :

```powershell
$env:SOUPLAS_TEST_DATABASE = "1"
try {
    uv run pytest tests/test_operations.py -k 'ad_lifecycle' -v
} finally {
    Remove-Item Env:SOUPLAS_TEST_DATABASE -ErrorAction SilentlyContinue
}
```

Sans cette variable, les tests qui exigent PostgreSQL sont sautes : un resultat
avec `skipped` n'est pas la preuve qu'ils ont ete executes. Le fichier de
configuration courant determine la base cible des tests ; utilisez le projet
local tel qu'il a ete configure.

## Exercice D : relier chaque outil a sa question

```powershell
uv run ruff check .
uv run mypy src
uv run alembic current
uv run alembic check
```

Ruff cherche notamment les imports et les problemes de code configures.
Mypy controle les usages de types declares. Alembic lit et compare la structure.
Pytest execute les scenarios. Aucun de ces outils ne remplace tous les autres.
Le code peut respecter les types et contenir une mauvaise regle metier ;
un test peut passer et laisser un chemin non teste.

## Questions de comprehension et corrections

Cherchez d'abord dans les fichiers. Comparez ensuite avec ces reponses.

| Question | Reponse |
|---|---|
| Ou est construite l'application ? | `main.py`, par `create_app()`, puis `app = create_app()` |
| Une route est-elle executee au moment de son import ? | Le decorateur enregistre le traitement ; son corps attend la requete correspondante |
| Qui apporte une session a la route ? | `get_db_session`, relie par `Depends` et les alias `Annotated` |
| Une session SQL est-elle un utilisateur connecte ? | Non : `AsyncSession` gere le travail SQL ; `AuthSession` est une table de sessions d'authentification |
| Quelle est la difference entre schema et modele ? | Pydantic decrit et valide des donnees ; le modele ORM decrit les tables et leur mapping Python |
| `add` suffit-il a confirmer une ligne en base ? | Non : il prepare sa persistance ; le flush execute l'ecriture et le COMMIT confirme la transaction |
| Pourquoi fournir `expected_version` ? | Pour refuser une decision fondee sur une version devenue ancienne |
| Que se passe-t-il si une exception sort de `session.begin()` ? | La transaction est annulee |
| Peut-on acceder au brouillon via la route publique d'article ? | Elle lit la projection approuvee correspondant a `published_version` |
| Ou sont les octets d'une image ? | Dans le stockage configure ; la base conserve metadonnees et references |
| Un abonne newsletter doit-il avoir un compte ? | Non : les abonnes et les utilisateurs sont deux ensembles distincts |
| Une campagne mise en file est-elle deja envoyee ? | Non : les livraisons attendent le traitement SMTP |
| Le GET d'une annonce incremente-t-il ses impressions ? | Non : le client doit declarer l'action avec un recu de mesure |
| Un secret dans `SecretStr` est-il chiffre sur disque ? | Non : cet objet masque sa representation usuelle |
| Que prouve `/ready` ? | Que son petit echange SQL a reussi, sans certifier l'ensemble du schema |
| Quelle base utilise un backend Docker ? | Le service `db:5432`, avec l'URL injectee depuis `DATABASE_URL_DOCKER` |
| Quelle base utilise le backend Windows configure ici ? | Le PostgreSQL du projet via `127.0.0.1:5433` |

## Votre fiche pour chaque fonction

Copiez cette fiche dans vos notes et remplissez-la en lisant une operation :

```text
Operation :
Route et methode HTTP :
Fichier et fonction de route :
Schema d'entree :
Dependances fournies :
Acteur et permission :
Methode du service :
Tables lues :
Tables modifiees :
Fichiers ou reseau utilises :
Debut et fin de transaction :
Version / verrous / historique :
Schema de sortie et statut HTTP :
Erreurs possibles :
Test qui verifie la regle :
Reformulation avec mes propres mots :
```

Une fonction est comprise lorsque vous pouvez expliquer son chemin normal,
un refus possible et la preuve de son comportement. Pour approfondir une ligne
encore obscure, gardez autour d'elle la signature, le contexte de transaction
et les types : ce contexte explique souvent pourquoi elle existe.
