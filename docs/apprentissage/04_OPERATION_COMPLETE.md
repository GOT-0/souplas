# 4. Une operation complete : creer une annonce

La creation d'une annonce constitue un exemple compact : elle contient une
entree HTTP, une validation, une permission, une transaction, une ecriture et
un historique. Il est possible d'etudier ce chemin sans creer de donnees reelles.

Ouvrez dans cet ordre :

1. [api/routes/advertising.py](../../src/souplas/api/routes/advertising.py), fonction `create`.
2. [schemas/advertising.py](../../src/souplas/schemas/advertising.py), classe `AdvertisementContent`.
3. [api/dependencies.py](../../src/souplas/api/dependencies.py), `CurrentPrincipal` et `AdvertisingDomain`.
4. [domains/advertising/service.py](../../src/souplas/domains/advertising/service.py), methodes `_transaction`, `create` et `_record`.
5. [models/advertising.py](../../src/souplas/models/advertising.py), `Advertisement` et `AdvertisementEvent`.
6. [tests/test_operations.py](../../tests/test_operations.py), test du cycle et de l'activation independante.

## 1. La route recoit, puis delegue

```python
@router.post("/campaigns", response_model=AdvertisementResponse, status_code=201)
async def create(
    body: AdvertisementContent, service: AdvertisingDomain, principal: CurrentPrincipal
) -> AdvertisementResponse:
    return await service.create(principal, body)
```

Le decorateur declare la methode POST, le chemin, le schema de sortie et le
statut de succes 201. `body` est le corps JSON valide. `service` et `principal`
sont fournis par les dependances. La ligne `return await ...` appelle la regle
metier, attend son resultat et le retourne a FastAPI.

Le chemin complet est `/api/v1/advertising/campaigns` apres assemblage des routeurs.
La fonction de route ne contient ni `INSERT`, ni decision d'autorisation.

## 2. Le schema examine les donnees

Dans `AdvertisementContent`, suivez les champs : annonceur, titre, description,
destination, langue, emplacement, priorite, image eventuelle et calendrier.
`Field` et `StringConstraints` imposent les limites. `AwareDatetime` exige un
fuseau pour les dates. `safe_destination` exige une URL HTTPS sans identifiants,
requete ou fragment. `schedule_image` exige une fin apres le debut et associe
image et texte alternatif. `extra="forbid"` refuse les champs non declares.

Ces controles portent sur les donnees, pas sur le droit de l'utilisateur.
Une erreur de validation produit HTTP 422. `api/errors.py` retire les valeurs
d'entree des messages d'erreur pour eviter de les renvoyer au client.

## 3. Les dependances donnent un utilisateur et un service

`get_principal` lit le Bearer du header `Authorization`. Il appelle
`AuthService.authenticate`, qui compare le hachage du jeton a celui d'une
session conservee en base. `_principal` verifie notamment le compte actif,
l'email confirme, le proprietaire de la session et son expiration ou sa revocation.

Le resultat `Principal` contient `user_id` et `session_id` ; ce n'est pas le
mot de passe, ni le jeton brut. `get_advertising_service` construit le service
avec `AuthService`. Dans le chemin normal de l'application, les dependances
utilisent la meme session de requete fournie par `get_db_session`.

Une session valide etablit l'identite. La permission et la MFA interne sont
verifiees ensuite par `authorize` dans la transaction metier. Cette nouvelle
verification evite de s'appuyer uniquement sur un controle fait plus tot.

## 4. Le service cree une transaction autorisee

```python
@asynccontextmanager
async def _transaction(self, principal: Principal, permission: str) -> AsyncIterator[None]:
    async with self.session.begin():
        await self.session.scalar(
            select(User.id).where(User.id == principal.user_id).with_for_update()
        )
        await self.auth.authorize(principal, permission)
        yield
```

Le decorateur permet d'utiliser cette fonction avec `async with`. `begin()`
delimite la transaction. La requete verrouille la ligne de l'acteur ; les
changements de ses droits utilisant ce meme verrou sont ainsi serialises.
`authorize` verifie la session, la MFA requise et la permission. `yield` rend
la main au corps de l'operation tout en gardant le contexte ouvert.

Une sortie normale confirme la transaction. Une exception annule les ecritures.
Ce verrou n'est pas un verrou sur tous les utilisateurs de la base.

## 5. Lire chaque ligne de `create`

```python
async def create(
    self, principal: Principal, data: AdvertisementContent
) -> AdvertisementResponse:
    async with self._transaction(principal, P.ADVERTISING_WRITE):
        await self._readable_image(principal, data.media_id)
        await self._media([data.media_id] if data.media_id else [])
        content = data.model_dump()
        content["destination_url"] = str(data.destination_url)
        row = Advertisement(created_by=principal.user_id, **content)
        self.session.add(row)
        return await self._record(principal, row, "created")
```

| Ligne de l'extrait | Ce qu'elle fait |
|---|---|
| `async def create` et sa signature | Definit l'operation avec un acteur, un contenu valide et un type de reponse |
| `_transaction(... ADVERTISING_WRITE)` | Ouvre une transaction exigeant le droit d'ecriture publicitaire |
| `_readable_image` | Verifie le droit de consulter l'image choisie ; le droit publicitaire ne donne pas automatiquement tous les droits medias |
| `_media(...)` | Verrouille les images concernees et exige qu'elles existent et soient actives ; une liste vide correspond a l'absence d'image |
| `data.model_dump()` | Transforme l'objet Pydantic en dictionnaire |
| `str(data.destination_url)` | Transforme l'objet URL Pydantic en texte pour la colonne SQL |
| `Advertisement(... **content)` | Prepare l'objet SQLAlchemy avec l'auteur ; les arguments du dictionnaire deviennent ses champs |
| `session.add(row)` | Enregistre l'objet dans la session en vue de sa persistance |
| `_record(... "created")` | Envoie les ecritures, prepare la reponse et ajoute l'evenement historique dans la meme transaction |

`_record` commence par `flush()`. L'insertion de la campagne permet de recuperer
son identifiant, sa version initiale et ses dates. `model_validate(row)` lit
les attributs ORM grace a `from_attributes=True` sur le schema de reponse.
`AdvertisementEvent` enregistre l'acteur, la version, la date, l'action et
l'instantane JSON. `model_dump(mode="json")` prepare notamment les UUID et
dates dans une forme compatible avec JSON. Le second `flush()` insere cet
evenement. Le COMMIT intervient a la sortie de `_transaction`.

```mermaid
sequenceDiagram
    participant R as Route
    participant S as AdvertisingService
    participant P as PostgreSQL
    R->>S: create(principal, contenu valide)
    S->>P: Transaction et controles d'acces
    S->>P: Verrous et controles des images eventuelles
    S->>P: INSERT advertising_campaigns au flush
    P-->>S: Identifiant, version, dates
    S->>P: INSERT advertising_events au flush
    S->>P: COMMIT si le contexte se termine normalement
    S-->>R: AdvertisementResponse
    Note over R,S: FastAPI serialise ensuite la reponse HTTP
```

Si l'evenement ne peut pas etre insere, la campagne de cette operation ne reste
pas seule en base : la transaction est annulee. La migration ajoute aussi des
contraintes et des triggers qui protegent certains invariants au niveau SQL.

## 6. Quatre situations a retrouver dans les tests

| Situation | Comportement | Test a rechercher |
|---|---|---|
| Un lecteur tente de creer une annonce | Permission refusee | `test_ad_rbac_denies_read_and_write` |
| Un auteur tente d'activer son contenu | Activation independante exigee | `test_any_historical_content_contributor_cannot_activate` |
| Une modification porte une ancienne version | Conflit HTTP 409 | `test_ad_lifecycle_versions_and_independent_activation` |
| Une suppression SQL cible l'historique | PostgreSQL refuse l'operation | `test_postgres_ad_history_and_content_guards` |

La version constitue un controle de concurrence : une action envoie
`expected_version`, le service la compare a la ligne verrouillee, puis augmente
la version apres une operation valide. Les verrous et la version ont donc des
roles complementaires.

Exercice : dessinez les tables touchees par une creation sans image. Correction :
les controles lisent notamment `users`, `auth_sessions` et les tables RBAC ;
les ecritures metier creent une ligne de `advertising_campaigns` et une de
`advertising_events`. Aucune commande SQL de votre part n'est necessaire pour cet exercice.
