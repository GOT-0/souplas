# 5. Lire la base, les relations et les migrations

Le [dictionnaire des tables](DICTIONNAIRE_BASE.md) decrit les 43 tables a partir
des modeles du projet. Il s'agit d'une description de structure, sans lecture
ni copie des donnees privees de PostgreSQL.

## Une classe Python, une table et des lignes

`User` est la classe de `models/identity.py`. `users` est son nom de table.
Une instance chargee de `User` represente une ligne. Une colonne comme `email`
correspond a un attribut de cet objet. SQLAlchemy decrit la correspondance ;
PostgreSQL conserve effectivement les valeurs.

```python
email: Mapped[str] = mapped_column(CITEXT(), nullable=False, unique=True)
```

`Mapped[str]` indique un attribut texte gere par le mapping ORM.
`mapped_column` declare la colonne. `CITEXT` permet notamment la comparaison
sans distinction de casse. `nullable=False` interdit l'absence de valeur SQL.
`unique=True` impose l'unicite. Le test PostgreSQL sur les emails verifie que
deux variantes de casse ne peuvent pas creer deux comptes distincts.

```python
user_id: Mapped[uuid.UUID] = mapped_column(
    UUID(as_uuid=True),
    ForeignKey("users.id", ondelete="RESTRICT"),
    primary_key=True,
)
```

Cet extrait de `UserProfile` utilise un UUID Python, reference `users.id` et
fait de `user_id` la cle primaire du profil. Un profil doit donc avoir un
utilisateur existant et un utilisateur ne peut pas avoir plusieurs lignes
de profil avec ce meme identifiant. La suppression du parent est refusee
tant qu'une reference avec cette regle la protege.

## Les notions SQL a reconnaitre

| Notion | Utilite | Exemple dans SouPlas |
|---|---|---|
| Cle primaire | Identifie une ligne de facon unique | `users.id` |
| Cle etrangere | Exige qu'une reference corresponde a un parent valide | `user_profiles.user_id` |
| Cle etrangere composee | Reference une combinaison exacte de valeurs | Article et numero de revision dans une mesure |
| UNIQUE | Refuse un doublon sur une ou plusieurs colonnes | Email, slug par langue, evenement par version |
| CHECK | Impose une condition a chaque ligne | Fin de campagne apres son debut |
| Index | Accelere certains acces selon les colonnes et conditions de la requete | Campagnes actives par langue et emplacement |
| Index partiel | Indexe seulement les lignes qui remplissent une condition | Attribution de role non revoquee |
| Transaction | Regroupe les changements dans une operation confirmee ou annulee | Campagne et evenement crees ensemble |
| Verrou de ligne | Coordonne des operations concurrentes sur la meme ligne | `with_for_update()` dans un service |
| Trigger | Execute une fonction SQL lors d'un INSERT, UPDATE ou DELETE | Refus de modifier un historique protege |
| JSONB | Conserve un document JSON utilisable dans PostgreSQL | Instantane d'une revision |
| TIMESTAMP avec fuseau | Conserve un instant comparable entre fuseaux | Expiration d'une session |

`default=uuid.uuid4` demande a SQLAlchemy de produire la valeur lors de
l'insertion ; `server_default=text("gen_random_uuid()")` donne a PostgreSQL
une valeur par defaut, utilisable egalement par une insertion SQL directe.
Une valeur declaree dans un modele n'est pas necessairement disponible des
la construction de l'objet : regardez quand le service appelle `flush()`.

Un index ne rend pas toute requete plus rapide et ajoute un cout aux ecritures.
Pour comprendre un index existant, rapprochez ses colonnes du `where`, du
`join` et du `order_by` des services qui interrogent cette table.

## Premier schema a comprendre : les droits

```mermaid
erDiagram
    users ||--o| user_profiles : possede
    users ||--o{ user_roles : recoit
    roles ||--o{ user_roles : est_attribue
    roles ||--o{ role_permissions : accorde
    permissions ||--o{ role_permissions : est_accordee
```

`get_permissions` suit les attributions actives d'un utilisateur, leurs roles
et les permissions explicitement accordees. Il filtre aussi le compte actif
et non supprime. La priorite d'un role n'ajoute aucun droit implicite.
Une revocation remplit `revoked_at` au lieu de supprimer l'attribution.

## Deuxieme schema : du travail de terrain au contenu public

```mermaid
flowchart LR
    P[reporting_proposals] --> R[reporting_reports]
    R --> RR[reporting_revisions]
    RR --> E[editorial_publications : rapport source et version]
    E --> T[editorial_translations : travail courant]
    E --> V[editorial_revisions : instantanes conserves]
    V --> L[editorial_live_translations : contenu approuve en ligne]
    L --> HTTP[Reponse publique]
```

Ce schema represente le parcours metier simplifie. Les relations SQL exactes,
y compris les liens retour et les cles composees, figurent dans le dictionnaire.
Les revisions permettent de savoir quel contenu a ete accepte, approuve ou
utilise par une campagne. `version` de travail et `published_version` ne
designent pas forcement la meme revision. Apres reouverture, le travail courant
peut changer alors que la version approuvee reste celle visible par le public.

## Les dix migrations

| Revision | Ce qu'elle ajoute |
|---|---|
| `0001_identity_rbac` | Utilisateurs, profils, roles, permissions et associations |
| `0002_rbac_catalog` | Catalogue initial des roles et de leurs droits |
| `0003_authentication` | Sessions, actions par jeton, MFA, limitation, audit et file email |
| `0004_reporters_reports` | Propositions, affectations, rapports, sources et historique |
| `0005_publications_revisions` | Publications multilingues, traductions et revisions |
| `0006_editorial_workflow` | Validation editoriale et projection du contenu publie |
| `0007_media` | Medias, historique et associations aux contenus |
| `0008_community` | Commentaires, signalements et moderation historisee |
| `0009_newsletter` | Abonnements, consentements, campagnes et livraisons SMTP |
| `0010_operations` | Publicite, mesures d'activite et index d'audit |

Une etape MVP et une migration ne sont pas la meme unite : certaines migrations
creent des tables, d'autres ajoutent des colonnes, contraintes, fonctions SQL
ou permissions. Le catalogue se construit progressivement sans remplacer
les donnees deja presentes.

Dans un fichier de migration, `revision` est son identifiant et `down_revision`
designe la precedente. `upgrade()` applique les changements vers cette version.
`downgrade()` decrit un retour ; plusieurs revisions refusent ce retour quand
il ferait perdre de l'historique. Lisez-les comme des operations reelles,
distinctes du simple changement d'un fichier Python.

## Ce que fait `migrations/env.py`

Il importe `models` pour charger toutes les tables dans `Base.metadata`.
Il lit l'adresse depuis `Settings`, configure la comparaison de types et
de valeurs par defaut, puis ouvre une connexion pour les migrations en ligne.
`run_sync` permet a l'outil Alembic d'utiliser son interface synchrone sur la
connexion geree par le moteur asynchrone. Les tests peuvent lui fournir une
connexion existante et un schema technique pour `alembic_version`.

La table `alembic_version` memorise la revision courante. Elle ne contient
pas une ligne de donnees metier ni une copie de chaque migration.

| Commande | Son effet |
|---|---|
| `uv run alembic history` | Affiche la chaine des revisions |
| `uv run alembic heads` | Affiche la ou les dernieres revisions des fichiers |
| `uv run alembic current` | Lit la revision effectivement appliquee a la base configuree |
| `uv run alembic check` | Compare les modeles et la structure SQL pour les changements detectables par l'autogeneration |
| `uv run alembic revision --autogenerate -m "..."` | Prepare un fichier de migration a relire ; ne l'applique pas |
| `uv run alembic upgrade head` | Execute les migrations manquantes sur la base configuree |

Les fonctions SQL et leurs triggers exigent aussi une lecture de la migration
et des tests : `alembic check` n'est pas une verification exhaustive de leur
logique, ni de toutes les contraintes possibles. `--sql` produit un script ;
il ne constitue pas une preuve d'execution dans PostgreSQL.

Pour cette formation, commencez par les commandes de lecture. Le schema du
projet est deja migre ; il n'est pas necessaire de generer ou d'appliquer une
nouvelle revision pour comprendre les fichiers.

Exercice : changer une classe dans `models` ajoute-t-il immediatement une
colonne a PostgreSQL ? Correction : non. Il faut preparer, relire et appliquer
une migration. SouPlas ne cree pas ses tables au demarrage par `create_all()`.
