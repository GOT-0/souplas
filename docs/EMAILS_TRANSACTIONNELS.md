# Emails transactionnels du parcours lecteur

## Parcours et jetons

| Parcours | Échéance | Protection |
|---|---|---|
| Inscription / renvoi de vérification | 24 heures | Jeton haché, un seul usage ; un renvoi invalide le précédent |
| Mot de passe oublié | 30 minutes | Jeton haché, un seul usage ; remplacement et expiration contrôlés ; toutes les sessions sont révoquées après réinitialisation |
| Confirmation newsletter | `NEWSLETTER_CONFIRMATION_HOURS`, 24 h par défaut | Jeton haché, un seul usage ; une nouvelle demande invalide la précédente |
| Désinscription newsletter | Durée de l'abonnement confirmé | Sans connexion, idempotente ; un nouveau consentement confirmé renouvelle le jeton et invalide l'ancien |

La désinscription n'est volontairement pas un lien à usage unique ni à échéance
courte : un ancien email doit permettre de quitter son abonnement. Recliquer
ne produit aucun nouvel événement et ne réactive rien. La confirmation, en
revanche, refuse la réutilisation. Un simple GET sur un lien newsletter ne
modifie aucun état : un clic explicite déclenche le POST.

Les emails d'authentification contiennent désormais un lien cliquable vers la
vérification ou la réinitialisation. Le jeton est transporté dans le fragment
`#token=...` ; la page le retire de l'adresse puis l'envoie par POST JSON.
Un formulaire permet encore de le saisir manuellement. Les liens newsletter le
transportent dans le fragment `#...`, retiré par la page avant son POST JSON.
Il n'est donc pas transmis dans le GET, les journaux d'accès ou le Referer.
Les erreurs HTTP n'exposent pas les valeurs reçues. Les demandes de renvoi,
réinitialisation et abonnement gardent une réponse générique et leurs quotas.

La vérification active le compte lecteur sans intervention d'un administrateur.
Après connexion, le lecteur peut commenter ; les articles restent publics.
L'activation manuelle existante reste
disponible pour les administrateurs ; elle ne prouve pas la possession de l'email.

Les réponses d'inscription et de récupération exposent uniquement le booléen
`email_configured`, commun aux adresses connues et inconnues. Le site affiche un
message clair lorsque `SMTP_HOST` ou `SMTP_FROM` manque. Ce booléen indique la
configuration, pas une livraison garantie : la file reprend les échecs limités.
Le lien de vérification créé depuis un article conserve son chemin de retour
autorisé ; après vérification et connexion, le lecteur retrouve cet article.

## Files persistantes et reprise

Les services écrivent le message chiffré avec `AUTH_ENCRYPTION_KEY` dans la même
transaction que la demande : `auth_mail_outbox` pour les comptes,
`newsletter_deliveries` pour confirmations, bienvenue et campagnes existantes.
Conserver cette clé lors des redémarrages et avec les sauvegardes.

Le processus commun traite les deux files :

```cmd
uv run python -m souplas.cli mail-worker
```

Il continue jusqu'à Ctrl+C, interroge les files toutes les 5 secondes, prend au
plus 20 candidats par file et par cycle et reprend après une indisponibilité de
la base. Options : `--interval 5`, `--limit 20`, `--once` (un seul cycle).
Les commandes `send-mail` et `send-newsletter` restent disponibles pour un lot.
L'API conserve sa tentative immédiate après une demande d'authentification ;
le worker assure la newsletter et les reprises, même sans nouvelle requête HTTP.

Les baux durent deux minutes ; chaque reprise consomme une tentative, y compris
après un arrêt brutal. Leur identifiant empêche un ancien processus d'acquitter
un message repris par un autre. Les erreurs conservent uniquement le nom de leur
classe, jamais la réponse SMTP, les identifiants, le corps ou le jeton. Le worker
n'imprime que des compteurs et des catégories d'erreurs. Les contenus sont effacés
après livraison, expiration ou abandon. Un Message-ID stable est réutilisé.
SMTP ne garantit pas exactement un envoi : une coupure après acceptation par le
serveur et avant l'acquittement en base peut entraîner un doublon. Les actions
sur les jetons restent protégées contre ce doublon.

La migration `0012_auth_mail_delivery` ajoute le lien au jeton, le bail et la date
de reprise à la file d'authentification. Les anciens messages non livrés restent
dans la file avec leur échéance et leur contenu chiffré. Leur jeton ne peut pas
être lié automatiquement sans déchiffrement en migration : un ancien email
éventuellement remplacé peut encore être livré, mais son jeton restera invalide.
Les nouveaux messages sont liés au jeton et écartés dès qu'il devient obsolète.
Mettre API et worker à jour ensemble, car l'ancien code ne renseigne pas les
nouvelles colonnes.

## Capture locale avec Mailpit

Depuis la racine, avec le `.env` déjà configuré pour PostgreSQL et le chiffrement :

```cmd
docker compose -f compose.yaml -f compose.mail.yaml --profile mail up -d --build
```

Cette commande migre la base, démarre l'API, le worker et Mailpit. L'override
redirige explicitement API et worker vers `mailpit:1025`, sans identifiants,
même si `.env` contient une configuration fournisseur. Il ne modifie pas `.env`.
Mailpit ne dispose d'aucune configuration de relais ou de transfert : les emails
sont capturés, aucun message n'est transmis à son destinataire réel.
Interface : <http://127.0.0.1:8025>. Les ports de capture sont liés à `127.0.0.1`.
Les messages de test sont éphémères et ne sont pas montés dans un volume.
L'image `latest` est réservée à ce montage de développement.
Référence : [Mailpit sous Docker](https://mailpit.axllent.org/docs/install/docker/).

Le site Next.js continue à se lancer dans un autre terminal :

```cmd
cd web
npm.cmd run dev
```

Pour une API et un worker exécutés directement sous Windows, démarrer seulement
Mailpit avec la même commande Compose suivie de `mailpit`, puis configurer :

```dotenv
APP_ENV=development
SMTP_HOST=127.0.0.1
SMTP_PORT=1025
SMTP_SECURITY=none
SMTP_USERNAME=
SMTP_PASSWORD=
SMTP_FROM=no-reply@example.org
AUTH_PUBLIC_BASE_URL=http://localhost:3000
NEWSLETTER_PUBLIC_BASE_URL=http://127.0.0.1:8000
```

Appliquer `uv run alembic upgrade head`, relancer l'API et lancer `mail-worker`.
Le mode SMTP sans TLS est refusé en production et avec des identifiants SMTP.
Pour arrêter la capture et le worker :

```cmd
docker compose -f compose.yaml -f compose.mail.yaml --profile mail stop mail-worker mailpit
```

## Fournisseur SMTP

Renseigner les variables du fournisseur dans `.env`, sans le versionner :

```dotenv
SMTP_HOST=smtp.example.org
SMTP_PORT=587
SMTP_SECURITY=starttls
SMTP_USERNAME=
SMTP_PASSWORD=
SMTP_FROM=no-reply@example.org
SMTP_TIMEOUT_SECONDS=20
MAIL_MAX_ATTEMPTS=5
MAIL_RETRY_SECONDS=60
AUTH_PUBLIC_BASE_URL=https://www.example.org
NEWSLETTER_PUBLIC_BASE_URL=https://api.example.org
```

Les identifiants sont soit tous les deux absents, soit tous les deux renseignés.
`SMTP_SECURITY=tls` correspond au TLS direct (habituellement port 465).
Les certificats sont vérifiés ; le débogage SMTP n'est jamais activé.
`SMTP_TIMEOUT_SECONDS` borne chaque opération socket (1 à 30 secondes), pas la
durée globale d'un lot. Les tentatives sont limitées à 5 par défaut (1 à 10),
espacées de 60, 120, 240 puis 480 secondes. La base de ce délai est configurable
de 1 à 3600 secondes. L'expiration du jeton reste prioritaire.

Redémarrer l'API et le worker après modification de l'environnement. Avec un
fournisseur, utiliser `docker compose --profile mail up -d --build` **sans**
`compose.mail.yaml`. Le Compose fourni reste une configuration de développement ;
le déploiement public et son durcissement restent hors de ce chantier.

## Vérification manuelle locale

1. Ouvrir `/compte/inscription`, créer `lecteur-test@example.org`, puis consulter
   Mailpit. Copier le jeton dans `/compte/verification`. La connexion doit réussir.
   Réutiliser le jeton : refus. Demander deux renvois avant vérification avec un
   autre compte : seul le dernier jeton doit fonctionner.
2. Ouvrir `/compte/mot-de-passe`. Le mail reçu indique `/compte/reinitialisation`.
   Changer le mot de passe, vérifier que l'ancien ne fonctionne plus, puis tenter
   de réutiliser le jeton : refus. Les sessions antérieures sont révoquées.
3. Sur `/fr`, remplir le formulaire newsletter et cocher le consentement.
   Dans Mailpit, ouvrir le lien puis confirmer explicitement. Un email de bienvenue
   arrive au prochain cycle. Un second usage du lien de confirmation est refusé.
4. Se déconnecter du site. Ouvrir le lien de désinscription du mail de bienvenue,
   cliquer et répéter : succès sans connexion, un seul changement de consentement.
   Se réabonner et confirmer : l'ancien lien de désinscription doit être refusé.
5. Arrêter Mailpit, demander un email, observer les seules catégories d'erreur
   dans les files, puis redémarrer Mailpit avant l'expiration du jeton. Le worker
   doit retenter après le délai. Les tests automatisés couvrent aussi l'épuisement
   des tentatives, les arrêts brutaux, les expirations et les acquittements périmés.

Contrôles : `uv run ruff check .`, `uv run mypy src`, puis `uv run pytest` avec
`SOUPLAS_TEST_DATABASE=1` pour exercer les transactions PostgreSQL. Ces tests
utilisent des schémas temporaires annulés en fin de test. Aucun email réel n'est
envoyé : transport simulé ou serveur SMTP éphémère sur la boucle locale.
Si le dossier temporaire Windows est inaccessible, créer `.tmp` puis ajouter
`--basetemp=.tmp/pytest-mail-local` à pytest (répertoire réservé à ces tests).

## Constats hors chantier

Les commentaires sont modérés **avant publication**. Ce comportement est conservé.
Le premier responsable correspond au rôle technique `admin` ; la procédure locale
existante est `docker compose exec api python -m souplas.cli create-admin`
(ou `uv run python -m souplas.cli create-admin`). Elle demande email, nom et mot de
passe masqué, refuse un email déjà inscrit ou un second administrateur initial,
trace l'amorçage. Les opérations internes exigent une session valide et leurs permissions RBAC.
Elle ne crée pas de rôle distinct nommé `directeur` et reste inchangée.
