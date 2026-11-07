# 3. Comment le backend communique avec PostgreSQL

Ouvrez [db/session.py](../../src/souplas/db/session.py),
[api/routes/health.py](../../src/souplas/api/routes/health.py),
[schemas/health.py](../../src/souplas/schemas/health.py) et
[core/config.py](../../src/souplas/core/config.py).

## Les deux trajets reseau du meme projet

```mermaid
flowchart LR
    W[Backend lance dans Windows] -->|DATABASE_URL : 127.0.0.1:5433| P[Port publie par Docker]
    P -->|Redirection vers 5432| D[PostgreSQL du service db]
    A[Backend lance dans Docker] -->|DATABASE_URL_DOCKER : db:5432| D
    D --- V[Volume souplas_postgres_data]
```

Le port HTTP 8000 appartient au backend. Le port Windows 5433 conduit a
PostgreSQL du projet, qui ecoute sur 5432 dans son conteneur. Le nom `db`
est resolu entre les services du reseau Compose. `localhost` designe
l'environnement ou le programme s'execute : Windows depuis Windows, le
conteneur lui-meme depuis un conteneur. L'installation PostgreSQL Windows
sur 5432 est distincte de celle du projet.

La forme d'une adresse de connexion est :

```text
postgresql+asyncpg://UTILISATEUR:SECRET_ENCODE@HOTE:PORT/BASE
```

Les mots en majuscules sont des emplacements explicatifs, pas des identifiants
a recopier. `postgresql` choisit le type de base et `asyncpg` son pilote asynchrone.
Le vrai secret reste dans la configuration privee.

`Settings` lit les variables du processus et `.env`. Une variable deja presente
dans le terminal a priorite sur le fichier. `get_settings()` est mis en cache :
un processus deja lance doit etre redemarre pour relire une configuration modifiee.
Dans Compose, les valeurs de `.env` sont utilisees pour renseigner l'environnement
des services ; `DATABASE_URL_DOCKER` devient leur variable `DATABASE_URL`.

`POSTGRES_PASSWORD` initialise le serveur lors de la premiere creation des donnees.
Une modification de cette variable ne remplace pas le mot de passe d'un volume
deja initialise. Le volume conserve les tables et leurs donnees entre les
redemarrages du conteneur. Ce fonctionnement explique pourquoi identifiants,
port et volume doivent etre compris ensemble.

## Lecture de `db/session.py`, ligne par ligne

Les numeros correspondent au fichier actuel ; utilisez `Ctrl+G` dans VS Code.

| Ligne | Code ou element | Explication |
|---|---|---|
| 1 | `AsyncIterator` | Type d'une fonction qui fournit une valeur puis peut reprendre de maniere asynchrone |
| 3 | Imports SQLAlchemy | Session asynchrone, fabrique de sessions et constructeur du moteur |
| 5 | `get_settings` | Importe l'acces a la configuration du projet |
| 7 | `settings = get_settings()` | Recupere les parametres valides au chargement du module |
| 9 | `create_async_engine(` | Cree le gestionnaire de connexions SQL ; ce n'est pas une instruction de creation des tables |
| 10 | `database_url.get_secret_value()` | Fournit l'adresse privee au moteur sans demander son affichage |
| 11 | `pool_pre_ping=True` | Verifie une connexion du pool avant sa reutilisation et permet de remplacer une connexion devenue invalide |
| 12 | `pool_size=5` | Configure cinq connexions conservees au maximum dans le pool, creees selon les besoins |
| 13 | `max_overflow=10` | Autorise jusqu'a dix connexions temporaires supplementaires pour ce moteur |
| 14 | `hide_parameters=True` | Masque les valeurs des parametres dans les journaux et erreurs SQLAlchemy ; cela ne chiffre pas les donnees et ne masque pas une chaine affichee ailleurs |
| 15 | `)` | Termine la construction du moteur |
| 16 | `async_sessionmaker(` | Configure la fabrique qui creera les sessions |
| 17 | `bind=engine` | Relie les sessions a ce moteur et donc a cette base |
| 18 | `class_=AsyncSession` | Choisit des sessions asynchrones |
| 19 | `expire_on_commit=False` | Les attributs deja charges ne sont pas automatiquement expires apres COMMIT ; cela facilite leur lecture sans requete implicite supplementaire |
| 20 | `)` | Termine la configuration de la fabrique |
| 23 | `async def get_db_session...` | Declare la dependance que FastAPI utilise pour fournir une session |
| 24 | `async with AsyncSessionFactory()` | Cree la session et garantit sa fermeture a la sortie du contexte |
| 25 | `try:` | Entoure la fourniture de la session pour gerer une erreur propagee |
| 26 | `yield session` | Met la session a disposition de la route et de ses services ; la fonction reprendra lors du nettoyage de la dependance |
| 27 | `except Exception:` | Recoit une exception qui remonte dans ce contexte |
| 28 | `await session.rollback()` | Annule une transaction encore ouverte |
| 29 | `raise` | Propage l'erreur apres nettoyage pour qu'elle soit traitee plus haut |

Les autres lignes sont des separations visuelles. Creer une session n'implique
pas de prendre immediatement une connexion physique : elle est obtenue lorsque
la session doit executer du SQL. Cette dependance ne fait pas de COMMIT automatique
des ecritures. Les services metier delimitent leurs transactions.

Le pool appartient a un moteur dans un processus. Si plusieurs processus du
backend sont lances, chacun dispose de son pool. Le plafond 5 + 10 de ce fichier
ne represente donc pas une limite globale pour toutes les instances de SouPlas.

## Lecture de `api/routes/health.py`, ligne par ligne

| Ligne | Element | Explication |
|---|---|---|
| 1 | `Annotated` | Permet d'ajouter une indication de dependance a un type |
| 3 | Imports FastAPI | Routeur, dependance, reponse modifiable et constantes de statut HTTP |
| 4 | `text` | Prepare une instruction SQL textuelle |
| 5 | `AsyncSession` | Type de la session injectee |
| 7 | `get_db_session` | Fournisseur explique ci-dessus |
| 8 | `HealthResponse` | Schema des donnees renvoyees |
| 10 | `router = APIRouter()` | Cree le groupe de routes de sante |
| 11 | `DatabaseSession = Annotated[...]` | Signifie : « ce parametre est une session fournie par `get_db_session` » |
| 14 | Decorateur GET `/live` | Enregistre la route de presence du serveur |
| 15 | `async def liveness` | Declare son traitement |
| 16 | `HealthResponse(status="ok")` | Repond sans contacter PostgreSQL |
| 19 | Decorateur GET `/ready` | Enregistre la route de disponibilite avec son schema de sortie |
| 20 | `async def readiness(` | Declare le traitement de disponibilite |
| 21 | `response: Response` | FastAPI fournit une reponse dont le code HTTP peut etre modifie |
| 22 | `session: DatabaseSession` | FastAPI fournit la session SQL grace a la dependance |
| 23 | `) -> HealthResponse` | Termine les parametres et indique le type de retour |
| 24 | `try:` | Tente le controle SQL |
| 25 | `await session.execute(text("SELECT 1"))` | Envoie un petit SQL a PostgreSQL et attend son resultat |
| 26 | `except Exception:` | Traite un echec de ce controle, par exemple une connexion refusee |
| 27 | Code HTTP 503 | Signale que la disponibilite de la base n'est pas confirmee |
| 28 | `status="unavailable"` | Produit le corps JSON correspondant a cet echec |
| 29 | `status="ok"` | Produit le corps de succes lorsque l'execution SQL s'est terminee |

Le schema `schemas/health.py` importe `Literal` a la ligne 1 et `BaseModel` a la
ligne 3. La ligne 6 declare la classe ; la ligne 7 limite `status` aux valeurs
`ok` et `unavailable`. Les lignes blanches separent les declarations.

`SELECT 1` verifie un echange avec la base. Il ne prouve pas que les tables ont
ete creees ou que la migration courante est la derniere : pour cela, utilisez
Alembic et les controles de structure de la seance 5.

## Ce qui se passe vraiment lors de la demande

```mermaid
sequenceDiagram
    participant C as Client
    participant F as FastAPI
    participant S as Session SQLAlchemy
    participant P as PostgreSQL
    C->>F: GET /api/v1/health/ready
    F->>S: get_db_session fournit une session
    F->>S: execute SELECT 1
    S->>P: Commande transportee par asyncpg
    P-->>S: Resultat 1
    S-->>F: Execution terminee
    F-->>C: HTTP 200 et JSON status ok
    Note over F,S: La dependance termine son contexte et ferme la session
```

Le nettoyage d'une dependance et l'envoi de la reponse sont orchestres par
FastAPI ; l'ordre detaille depend de son cycle de traitement. A la fin du
contexte, la session libere ses ressources. Une transaction de lecture encore
ouverte est terminee sans confirmer d'ecriture. A l'arret de l'application,
`lifespan` dans `main.py` appelle `engine.dispose()` pour liberer le pool.

## Un point utile pour comprendre psql

La commande `docker compose exec db psql -U souplas -d souplas` execute psql
**dans le conteneur**. Sans option `-h`, psql peut utiliser le socket local du
serveur. Son succes et celui d'une connexion TCP depuis Windows ne testent pas
necessairement la meme regle d'authentification. Le endpoint `/ready`, lance
depuis Windows avec la configuration du projet, teste le trajet du backend.

Exercice : si `/live` repond 200 et `/ready` repond 503, ou cherchez-vous ?
Correction : configuration de la connexion, disponibilite du conteneur,
port, identifiants et serveur joint. `liveness` ne fait aucune requete SQL.
