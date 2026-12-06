# Comptes et espace de rédaction

Le site Next.js dans `web/` contient maintenant `/compte/*` et `/redaction/*`. FastAPI reste l'autorité pour la connexion, les permissions et toutes les transitions de statut. Le navigateur n'accède jamais directement à PostgreSQL. Les formulaires Next.js appellent l'API depuis le serveur.

## Parcours disponibles

| Interface | Fonction |
|---|---|
| `/compte/inscription` | Inscription au rôle `reader` uniquement |
| `/compte/verification` | Validation du jeton reçu par email et renvoi éventuel |
| `/compte/connexion` | Connexion par email et mot de passe, puis redirection selon les permissions |
| `/compte/mot-de-passe`, `/compte/reinitialisation` | Demande et utilisation d'un jeton de réinitialisation |
| `/compte/commentaires` | Suivi des commentaires et signalements, modification et retrait de ses commentaires |
| `/redaction` | Tableau de bord selon les permissions de l'utilisateur |
| `/redaction/propositions`, `/redaction/rapports` | Création, rédaction et décisions des reporters et éditeurs |
| `/redaction/publications/nouvelle` | Créer un brouillon avec un titre et une langue, puis le reprendre depuis Publications |
| `/redaction/publications/retraits` | Suivre les demandes de retrait et leurs décisions, puis ouvrir la fiche concernée |
| `/redaction/publications/une` | Rechercher et ordonner jusqu’à trois titres de une, ou revenir au mode automatique (`homepage.manage`) |
| `/redaction/publications`, `/redaction/medias` | Traductions, validation, publication et images |
| `/redaction/newsletter`, `/redaction/newsletter/{id}` | Brouillons de campagne, choix des articles publiés, validation et historique ; auto validation auditée pour `super_admin` |
| `/redaction/publicite`, `/redaction/publicite/{id}` | Brouillons d'annonces, calendrier, activation, suspension, archivage et historique ; auto activation auditée pour `super_admin` |
| `/redaction/equipe` | Recherche, activation manuelle des comptes en attente, attribution/révocation des rôles |
| `/redaction/administration` | Vue d'ensemble des indicateurs et accès aux opérations |
| `/redaction/administration/moderation` | Décision sur les commentaires et signalements |
| `/redaction/administration/audit` | Consultation des événements d'audit |
| `/redaction/administration/abonnements` | Filtrage des abonnements newsletter et historique des consentements, réservé aux administrateurs |
| `/redaction/administration/statistiques` | Vues, impressions et clics par jour, langue et version, avec filtres et pagination |

L'API applique toujours le RBAC, y compris lorsqu'un formulaire est appelé directement. Les pages masquent les actions sans permission pour faciliter la navigation. Les transitions transmettent la version attendue de l'objet afin de signaler les conflits de modification. Les révisions et événements d'audit restent gérés par les services FastAPI.

Un compte créé dans l'interface est actif immédiatement avec le seul rôle `reader`. La vérification de l'adresse par email reste possible si SMTP est configuré, mais ne bloque plus la connexion. Les anciens comptes encore en attente peuvent être activés par un administrateur ; cette action est tracée et ne marque pas l'adresse email comme vérifiée. Un administrateur peut attribuer les rôles `reporter`, `editor` ou `admin` dans `/redaction/equipe`. Seul un `super_admin` peut y attribuer ce rôle. Le premier administrateur et sa promotion se font avec la [procédure d'amorçage](AUTHENTICATION.md). L'inscription publique ne donne jamais de rôle interne.

Le compte lecteur actif accede a `/compte/commentaires` depuis la page publique
`/{lang}/commentaires` ou
sa page d'accueil de compte. Il y voit ses commentaires en attente, publies,
refuses, masques ou retires, et ses signalements. Une modification remet le
commentaire en attente. Sur un article publie, il peut repondre a un commentaire
racine approuve et signaler un commentaire visible. Les actions restent soumises
aux permissions, aux limites et a la version courante de l'objet dans FastAPI.

Le suivi des abonnements newsletter est réservé aux comptes ayant
`newsletter.subscribers.read`. Les filtres d'état et de langue, la pagination et
l'historique utilisent les routes privées existantes. Les abonnements sont
indépendants des comptes lecteurs : une adresse inscrite n'est pas reliée
automatiquement à un compte. Le désabonnement par lien email reste accessible
sans connexion ; cette page ne modifie aucun consentement.

Dans `/redaction/newsletter`, un compte avec `newsletter.write` prépare un
brouillon par langue en choisissant de 1 à 20 articles publiés. Les articles
peuvent être sélectionnés sur plusieurs pages. Une modification incrémente la
version et reste tracée. La mise en file exige `newsletter.send` et une personne
qui n'a jamais créé ou modifié cette campagne ; l'API revérifie les versions
publiées et les abonnés confirmés. Le worker SMTP traite ensuite la file.
L'annulation motivée écarte les messages encore en attente. Aucun envoi ne se
produit lors de la seule création ou modification d'un brouillon.

Dans `/redaction/publicite`, un compte avec `advertising.write` prépare une
annonce et son calendrier. Le formulaire choisit le décalage horaire d'Haïti
selon chaque date et permet de le corriger. Seul un compte avec
`advertising.manage` peut activer, suspendre ou archiver ; l'activation est
refusée à toute personne ayant créé ou modifié le contenu. L'API impose les
permissions et la version attendue à chaque transition. Les annonces actives
apparaissent sur l'accueil ou les pages d'article pendant leur période de
diffusion. La page de statistiques requiert `analytics.read` et propose une
période de 90 jours au maximum ; les compteurs ne sont pas des visiteurs uniques.

## Démarrage local

Depuis le dépôt, démarrer PostgreSQL et FastAPI comme indiqué dans `README.md`. Puis :

```powershell
Set-Location web
npm.cmd install
npm.cmd run init:session
npm.cmd run dev
```

`init:session` crée ou conserve `WEB_SESSION_KEY` dans `web/.env.local` sans afficher la clé. Ce fichier est ignoré par Git. La valeur doit être conservée entre redémarrages : la changer déconnecte les sessions web existantes. Le cookie de session contient les jetons chiffrés avec AES-GCM, est `HttpOnly` et `SameSite=Strict`, et devient `Secure` en production. `SOUPLAS_API_URL` vaut `http://127.0.0.1:8000` par défaut ; on peut le définir dans `web/.env.local` si l'API écoute ailleurs. Ne placez pas `DATABASE_URL` dans le site web.

La vérification email facultative et la réinitialisation sont disponibles avec SMTP et le worker d'envoi. Le guide [Emails transactionnels](EMAILS_TRANSACTIONNELS.md) décrit leur capture locale dans Mailpit. Les jetons des liens sont placés dans le fragment de l'URL, retiré par le formulaire avant son POST ; ils ne sont pas transmis dans les requêtes GET ni les journaux d'accès.

## Vérifier

```powershell
Set-Location web
npm.cmd run typecheck
npm.cmd run build
npm.cmd run test:smoke
npm.cmd run test:workspace
npm.cmd run test:reader
npm.cmd run test:subscriptions
npm.cmd run test:newsletter
npm.cmd run test:operations
npm.cmd run test:editorial-history
```

`test:workspace` utilise une API locale de test pour vérifier l'inscription, la connexion sans TOTP, le contrôle d'accès lecteur, le cookie chiffré, les rôles, la modération et l'audit. Les tests Python du backend vérifient les permissions et la persistance contre PostgreSQL lorsque `SOUPLAS_TEST_DATABASE=1` est défini. Les tests navigateur ne remplacent pas ces tests d'intégration.
`test:reader` vérifie dans le navigateur la réponse à un commentaire, le signalement, le suivi du compte, la modification et le retrait avec une API locale fictive.
`test:subscriptions` vérifie les droits, les filtres, la pagination et l'historique de la page newsletter avec une API locale fictive.
`test:newsletter` vérifie dans le navigateur la création, la modification, la mise en file par un autre compte et l'annulation d'une campagne, sans envoyer d'email.
`test:operations` vérifie la préparation d'une annonce, l'activation par un
autre compte, son affichage public, les reçus de mesure et les filtres des
statistiques avec une API fictive.
