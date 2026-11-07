# 6. Lire tous les domaines, dans l'ordre du MVP

Pour chaque domaine, utilisez le meme ordre : route, schema, service, modele,
migration, test. L'[index](INDEX_CODE.md) permet d'atteindre chaque definition.
Les documents techniques existants donnent les contrats et les limites des API.

## 1. Identites et RBAC

Question : comment une personne obtient-elle le droit d'effectuer une action ?

- Lisez [models/identity.py](../../src/souplas/models/identity.py) pour les six tables.
- Suivez `get_permissions`, `assign_role` et `revoke_role` dans
  [domains/identity/rbac.py](../../src/souplas/domains/identity/rbac.py).
- Reliez-les aux routes de [api/routes/identity.py](../../src/souplas/api/routes/identity.py)
  et aux methodes de `AuthService` qu'elles appellent.
- Consultez [RBAC.md](../RBAC.md), les migrations 0001/0002 et
  [test_rbac.py](../../tests/test_rbac.py).

Retenez les relations utilisateur-role-permission, les droits explicites et
la conservation des attributions revoquees. `PermissionCode` declare un
catalogue de droits ; la presence d'un droit ne prouve pas qu'une route existe
pour toute operation imaginable. Retrouvez son usage dans les services.
Le profil est notamment lu par `/auth/me` ; l'index montre les routes actuellement exposees.

A expliquer : pourquoi un role a forte priorite ne donne-t-il pas automatiquement
les permissions d'un administrateur ?

## 2. Authentification

Question : comment reconnaitre un utilisateur sans conserver son mot de passe brut ?

Lisez [schemas/auth.py](../../src/souplas/schemas/auth.py),
[api/routes/auth.py](../../src/souplas/api/routes/auth.py), puis
[domains/auth/service.py](../../src/souplas/domains/auth/service.py).
Suivez successivement `register`, `verify_email`, `login`, `authenticate`,
`authorize`, `refresh` et `logout`. Lisez ensuite `start_mfa`, `confirm_mfa`
et le parcours de reinitialisation.

[security.py](../../src/souplas/domains/auth/security.py) explique le hachage,
le chiffrement et les codes MFA. [mail.py](../../src/souplas/domains/auth/mail.py)
explique le transport SMTP et la file d'emails. Les tables sont dans
[models/auth.py](../../src/souplas/models/auth.py), la migration dans 0003,
et les exemples dans `tests/test_auth*.py`. Consultez [AUTHENTICATION.md](../AUTHENTICATION.md).

Retenez la distinction entre identite reconnue, permission accordee et MFA
requise pour les comptes internes. Le renouvellement remplace les jetons ;
la reutilisation d'un ancien jeton de renouvellement est traitee comme un rejeu.
Les emails utilisent une file chiffree ; les routes d'authentification peuvent
declencher leur traitement en tache de fond si SMTP est configure.

A expliquer : une session valide suffit-elle pour activer une annonce ?

## 3. Reporters et rapports

Question : comment un sujet de terrain devient-il un rapport accepte ?

Lisez les fichiers `reporting.py` dans `api/routes`, `schemas` et `models`,
puis [domains/reporting/service.py](../../src/souplas/domains/reporting/service.py).
Suivez `create_proposal`, `submit_proposal`, `decide_proposal`, `create_report`,
`submit_report` et `review_report`. Consultez la migration 0004,
[REPORTING.md](../REPORTING.md), `test_reporting.py` et `test_reporting_api.py`.

Une proposition de sujet et un rapport sont deux objets. Les affectations
designent les reporters charges du sujet. Le rapport contient du travail de
terrain et des sources ; son acceptation permet son utilisation editoriale.
Les revisions preservent le contenu examine. Un rapport accepte n'est pas
encore un article public.

A expliquer : dans quelle table retrouvez-vous les sources du rapport et
dans quel schema public ces informations ne doivent-elles pas apparaitre ?

## 4. Publications multilingues et revisions

Question : comment transformer un rapport accepte en article fr/ht/en ?

Lisez [schemas/editorial.py](../../src/souplas/schemas/editorial.py),
[models/editorial.py](../../src/souplas/models/editorial.py), puis les methodes
`create`, `add_translation`, `update_translation`, `revision` et `restore`
dans [domains/editorial/service.py](../../src/souplas/domains/editorial/service.py).
Reliez-les a `api/routes/editorial.py`, a la migration 0005 et a `test_editorial.py`.

Une publication regroupe les variantes linguistiques. Une traduction contient
le slug et le texte pour une langue. Une revision est un instantane conserve.
Restaurer une revision produit une nouvelle version de travail et conserve
l'historique precedent. Consultez [EDITORIAL.md](../EDITORIAL.md).

A expliquer : pourquoi un article peut-il avoir plusieurs slugs et pourquoi
leur unicite est-elle controlee par langue ?

## 5. Validation editoriale et lecture publique

Question : quelle version exacte le public peut-il lire ?

Dans le meme service, suivez `submit`, `review`, `publish`, `reopen` et `withdraw`.
Ouvrez ensuite [domains/editorial/public.py](../../src/souplas/domains/editorial/public.py)
et [api/routes/publications.py](../../src/souplas/api/routes/publications.py).
Consultez la migration 0006 et `test_editorial_workflow.py`.

```text
brouillon -> soumis -> approuve -> publie
                 -> corrections demandees -> nouveau travail
publie -> reouvert pour correction, avec ancienne version encore publique
publie -> retire, sans effacer les revisions
```

Ce dessin indique les principaux parcours ; les conditions exactes et les
autres transitions autorisees se trouvent dans les methodes du service.
La relecture doit etre independante des contributions de contenu. Lors de la
publication, l'instantane approuve alimente `editorial_live_translations`
et les associations publiques de medias. `_query` du service public joint
la version en ligne a `published_version`, plutot que de servir le brouillon.

A expliquer : pourquoi `_query` ne filtre-t-il pas simplement `status == "published"` ?

## 6. Medias

Question : ou sont les images et quand deviennent-elles publiques ?

Suivez les routes de [api/routes/media.py](../../src/souplas/api/routes/media.py),
puis `upload`, `archive` et `PublicMediaService.content` dans
[domains/media/service.py](../../src/souplas/domains/media/service.py).
Lisez [storage.py](../../src/souplas/domains/media/storage.py), `models/media.py`,
la migration 0007, `test_media*.py` et [MEDIA.md](../MEDIA.md).

Le fichier image se trouve dans le stockage configure, normalement `var/media`.
PostgreSQL conserve sa description, son empreinte, ses dimensions et ses droits,
ainsi que les associations aux contenus. Les images sont decodees et normalisees.
Leur acces public depend d'une reference par un article en ligne ou une annonce
actuellement visible. Il n'existe pas de dossier public monte sans controle
qui rendrait toute la bibliotheque accessible.

A expliquer : comment `storage_key` permet-il de retrouver les octets sans
enregistrer le fichier entier dans une colonne SQL ?

## 7. Commentaires et moderation

Question : quelles contributions un lecteur peut-il voir ?

Lisez `community.py` dans routes, schemas et modeles, puis
[domains/community/service.py](../../src/souplas/domains/community/service.py)
et [public.py](../../src/souplas/domains/community/public.py).
Suivez creation, modification, moderation, signalement et resolution.
Consultez la migration 0008, `test_community*.py` et [COMMUNITY.md](../COMMUNITY.md).

Un nouveau commentaire attend une moderation. Sa modification le remet en
attente. La visibilite d'une reponse depend aussi du parent et de l'article.
Un signalement vise la version precise du commentaire ; les decisions
conservent leurs traces. Le retrait logique et la conservation de l'historique
permettent la moderation sans perdre les versions examinees.

A expliquer : pourquoi la modification d'un commentaire deja publie ne doit-elle
pas mettre directement le nouveau texte en ligne ?

## 8. Newsletter

Question : comment envoyer une campagne seulement aux personnes qui l'ont acceptee ?

Lisez [subscriptions.py](../../src/souplas/domains/newsletter/subscriptions.py)
pour abonnement, confirmation et desabonnement. Suivez ensuite `create`,
`queue` et `cancel` dans [service.py](../../src/souplas/domains/newsletter/service.py),
puis `_claim` et `send_newsletter_mail` dans
[mail.py](../../src/souplas/domains/newsletter/mail.py).
Routes, schemas et modeles sont dans les fichiers `newsletter.py` correspondants.
Consultez la migration 0009, `test_newsletter*.py` et [NEWSLETTER.md](../NEWSLETTER.md).

Les abonnes ne sont pas obligatoirement des utilisateurs du site. Le consentement
est confirme par email. Les campagnes reprennent les revisions d'articles
publies dans une langue. Une validation independante fixe les destinataires
et place les messages chiffres dans une file. Un processus d'envoi reclame
les messages, termine sa transaction, contacte SMTP, puis enregistre le resultat
dans une autre transaction. Les tentatives et les baux de traitement coordonnent
les reprises. Une panne autour de l'envoi peut laisser une livraison incertaine ;
la base et SMTP ne partagent pas une transaction unique garantissant un seul envoi.

La commande `send-newsletter` est une operation reelle d'envoi, pas un exercice
de lecture. Les petites pages de confirmation sont dans `api/newsletter_pages.py`.

A expliquer : pourquoi ne pas garder les verrous PostgreSQL pendant la connexion SMTP ?

## 9. Publicite, statistiques et audit

Question : comment piloter l'activite sans exposer les donnees internes ?

La seance 4 etudie deja la publicite. Continuez avec `transition` et
`PublicAdvertisingService.placements`. Pour les statistiques, lisez
[domains/analytics/service.py](../../src/souplas/domains/analytics/service.py) :
`receipt`, `record`, `daily`, `overview` et `purge_expired`. Pour l'audit,
lisez [audit.py](../../src/souplas/domains/analytics/audit.py) et son `union_all`.
Les contrats se trouvent dans les schemas et les routes `advertising.py` et
`analytics.py`. Consultez la migration 0010, `test_operations.py` et [OPERATIONS.md](../OPERATIONS.md).

Les annonces ont un calendrier et une activation independante. Les mesures
comptent des actions declarees, par contenu, version, langue et jour en Haiti ;
elles ne mesurent pas des visiteurs uniques. Un recu court, conserve sous
forme de hachage, limite les doublons d'une action. L'audit reunit les metadonnees
des historiques existants, avec la permission `audit.read`, sans copier leurs
instantanes ou leurs secrets dans la reponse.

A expliquer : pourquoi ouvrir un article avec GET n'augmente-t-il pas automatiquement
le compteur, et pourquoi un clic publicitaire exige-t-il une impression prealable ?

## Les fichiers transversaux a terminer

Apres les domaines, lisez `api/errors.py` pour la traduction des exceptions,
`api/media_limits.py` pour la limite des corps d'import d'images et `main.py`
pour CORS, les en-tetes de cache et le cycle de vie. CORS controle des acces
entre origines dans le navigateur ; il ne remplace pas les permissions RBAC.

Lisez `cli.py` pour les operations locales et `scripts/diagnose_database.py`
pour le diagnostic. `scripts/configure_auth.py` traite la configuration de la
cle de chiffrement ; une cle utilisee pour des donnees existantes doit etre
comprise avant toute modification. Terminez par `Dockerfile`, `compose.yaml`,
`pyproject.toml`, `alembic.ini` et `migrations/env.py` pour relier execution,
dependances et migrations.
