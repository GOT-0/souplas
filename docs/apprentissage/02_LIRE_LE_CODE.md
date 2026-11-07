# 2. Lire le Python utilise dans SouPlas

Gardez ce document a cote des sources. Les exemples reprennent les formes du
projet ; les petits extraits simplifies servent a expliquer une notation.

| Notation | Signification dans le projet |
|---|---|
| `from ... import ...` | Rend un nom d'un autre module utilisable ici ; du code de module peut etre execute lors de l'import |
| `class Settings(BaseSettings)` | Definit une classe en reutilisant le comportement de `BaseSettings` |
| `def ...` | Definit une fonction ; son corps attend un appel pour s'executer |
| `async def ...` | Definit une fonction asynchrone, utilisee ici pour des operations qui attendent souvent la base ou le reseau |
| `await operation(...)` | Attend le resultat d'une operation asynchrone ; l'execution peut laisser avancer d'autres taches pendant l'attente |
| `self` | L'instance sur laquelle une methode travaille, par exemple un service avec sa session |
| `__init__` | Initialise une instance creee par un appel comme `AdvertisingService(auth)` |
| `x: str` | Annotation indiquant le type attendu ; elle ne valide pas seule une valeur Python a l'execution |
| `-> HealthResponse` | Indique le type du resultat ; FastAPI et Pydantic ajoutent leur propre validation HTTP |
| `str \| None` | La valeur peut etre une chaine ou etre absente |
| `list[PublicAdvertisement]` | Liste dont les elements sont des reponses publiques d'annonce |
| `Annotated[T, Depends(...)]` | Associe au type une instruction utilisee par FastAPI pour fournir la dependance |
| `@router.get(...)` | Enregistre la fonction qui suit comme point d'entree HTTP GET |
| `@field_validator(...)` | Ajoute une regle Pydantic de validation d'un champ |
| `async with ...` | Entre dans un contexte puis execute sa sortie, meme si une exception survient |
| `yield session` | Fournit la session a l'appelant et reprend ensuite pour terminer le contexte |
| `try / except / raise` | Execute, traite certaines erreurs et propage ou declenche une exception |
| `_nom` | Convention signalant un outil interne a la classe ou au module ; ce n'est pas une interdiction imposee par Python |
| `**content` | Developpe un dictionnaire en arguments nommes, par exemple `headline=...` |
| `f"...{value}..."` | Construit une chaine en inserant la valeur d'une expression |
| `[... for row in rows]` | Construit une liste a partir des lignes d'un resultat |

## Trois classes qui se ressemblent

```python
# Forme d'un schema HTTP Pydantic :
class HealthResponse(BaseModel):
    status: Literal["ok", "unavailable"]
```

Cette classe decrit les deux valeurs autorisees dans la reponse HTTP de sante.
Elle ne cree pas une table.

```python
# Extrait d'un modele SQLAlchemy :
class User(TimestampMixin, Base):
    __tablename__ = "users"
```

Cette classe declare une correspondance avec la table `users`. `TimestampMixin`
ajoute les colonnes de dates communes. La declaration en Python enregistre
des metadonnees ; la creation effective de la table est faite par la migration.

```python
class AdvertisingService:
    def __init__(self, auth: AuthService) -> None:
        self.auth, self.session = auth, auth.session
```

Ce service conserve deux references : les operations d'authentification et
la session SQL partagee. Il n'ouvre pas une nouvelle base a chaque methode.

## Une requete SQLAlchemy se construit avant de s'executer

```python
select(User.id).where(User.id == principal.user_id).with_for_update()
```

`select` prepare une lecture, `where` ajoute un filtre et `with_for_update`
demande un verrou SQL sur la ligne trouvee. `User.id == ...` construit ici une
expression SQL grace au comportement de la colonne SQLAlchemy.

```python
await self.session.scalar(...)
```

C'est cet appel qui execute la requete et attend une valeur. `scalar` retourne
la premiere colonne de la premiere ligne, ou `None` si le resultat est vide.
Pour des operations simples attendues uniques, c'est pratique. `scalars`
donne plusieurs valeurs de la premiere colonne. `execute` donne un resultat
plus general, qui peut contenir plusieurs colonnes par ligne.

Dans une **session ORM**, `select(User)` permet de recuperer des instances de
`User`. Sur une **connexion SQL brute**, la meme selection donne des colonnes
SQL. Cette difference explique pourquoi certains tests choisissent explicitement
`select(AdvertisementEvent.details)` lorsqu'ils utilisent `auth_db.connection`.

## Ajouter, envoyer et confirmer sont trois moments

```python
self.session.add(row)
await self.session.flush()
```

`add` attache l'objet a la session et prepare sa persistance. `flush` envoie
les ecritures SQL en attente, ce qui permet notamment d'obtenir l'identifiant
et les valeurs produites par PostgreSQL. Cela ne valide pas encore toute la
transaction. La sortie normale de `async with session.begin()` la confirme
par un COMMIT ; une exception provoque un ROLLBACK.

Un `return` a l'interieur de ce bloc n'evite pas sa sortie : Python termine
d'abord le contexte avant de remettre le resultat a l'appelant.

## Secrets : trois mecanismes differents

`SecretStr` masque une valeur dans les representations usuelles. Il ne chiffre
pas le fichier `.env` ni une colonne SQL. `get_secret_value()` donne acces a la
valeur necessaire pour une connexion ou un calcul ; ne l'affichez pas.

Le hachage des mots de passe sert a les verifier sans conserver le mot de passe
initial. Le hachage des jetons sert a retrouver et verifier un jeton presente.
Le chiffrement des files d'emails sert a recuperer le contenu au moment de
l'envoi. Ces usages se trouvent dans `domains/auth/security.py` et les fichiers
`mail.py`. Les jetons de session actuels sont opaques : cherchez leur empreinte
en base plutot qu'un contenu JWT a decoder.

Exercice : dans `AdvertisingService.create`, classez `model_dump`, `add`,
`flush` et `authorize` entre transformation, preparation d'ecriture, execution
SQL et controle d'acces. Correction : dans cet ordre, transformation,
preparation d'ecriture, execution SQL et controle d'acces.
