# Comptes et espace de rédaction

Le site Next.js dans `web/` contient maintenant `/compte/*` et `/redaction/*`. FastAPI reste l'autorité pour la connexion, les permissions et toutes les transitions de statut. Le navigateur n'accède jamais directement à PostgreSQL. Les formulaires Next.js appellent l'API depuis le serveur.

## Parcours disponibles

| Interface | Fonction |
|---|---|
| `/compte/inscription` | Inscription au rôle `reader` uniquement |
| `/compte/attente` | Confirmation de l'inscription en attente d'une activation administrateur |
| `/compte/verification` | Validation du jeton reçu par email et renvoi éventuel |
| `/compte/connexion` | Connexion, code MFA ou code de récupération si activé |
| `/compte/mot-de-passe`, `/compte/reinitialisation` | Demande et utilisation d'un jeton de réinitialisation |
| `/compte/mfa` | Configuration de l'application d'authentification, codes de récupération affichés une seule fois |
| `/redaction` | Tableau de bord selon les permissions de l'utilisateur |
| `/redaction/propositions`, `/redaction/rapports` | Création, rédaction et décisions des reporters et éditeurs |
| `/redaction/publications`, `/redaction/medias` | Traductions, validation, publication et images |
| `/redaction/equipe` | Recherche, activation manuelle des comptes en attente, attribution/révocation des rôles |
| `/redaction/administration` | Vue d'ensemble des indicateurs et accès aux opérations |
| `/redaction/administration/moderation` | Décision sur les commentaires et signalements |
| `/redaction/administration/audit` | Consultation des événements d'audit |

L'API applique toujours le RBAC, y compris lorsqu'un formulaire est appelé directement. Les pages masquent les actions sans permission pour faciliter la navigation. Les transitions transmettent la version attendue de l'objet afin de signaler les conflits de modification. Les révisions et événements d'audit restent gérés par les services FastAPI.

Un compte créé dans l'interface est lecteur et reste en attente. Sans SMTP, un administrateur l'active explicitement dans `/redaction/equipe`. Cette approbation est tracée et ne marque pas l'adresse email comme vérifiée. L'administrateur peut ensuite attribuer les rôles `reporter` ou `editor`. Tout compte interne doit activer la MFA avant d'utiliser la rédaction. Le premier administrateur se crée avec la procédure d'amorçage de `docs/AUTHENTICATION.md` ; l'inscription publique ne donne jamais ce rôle.

## Démarrage local

Depuis le dépôt, démarrer PostgreSQL et FastAPI comme indiqué dans `README.md`. Puis :

```powershell
Set-Location web
npm.cmd install
npm.cmd run init:session
npm.cmd run dev
```

`init:session` crée ou conserve `WEB_SESSION_KEY` dans `web/.env.local` sans afficher la clé. Ce fichier est ignoré par Git. La valeur doit être conservée entre redémarrages : la changer déconnecte les sessions web existantes. Le cookie de session contient les jetons chiffrés avec AES-GCM, est `HttpOnly` et `SameSite=Strict`, et devient `Secure` en production. `SOUPLAS_API_URL` vaut `http://127.0.0.1:8000` par défaut ; on peut le définir dans `web/.env.local` si l'API écoute ailleurs. Ne placez pas `DATABASE_URL` dans le site web.

La vérification email et la réinitialisation par email sont reportées pour le parcours courant. Leur livraison dépend du SMTP configuré dans le `.env` du backend. Aucun jeton n'est placé dans l'URL. Les codes MFA de récupération ne sont affichés qu'au moment de la configuration : conservez-les hors ligne.

## Vérifier

```powershell
Set-Location web
npm.cmd run typecheck
npm.cmd run build
npm.cmd run test:smoke
npm.cmd run test:workspace
```

`test:workspace` utilise une API locale fictive pour vérifier l'inscription, l'activation administrateur, le contrôle d'accès lecteur, le cookie chiffré, la MFA, les rôles, la modération et l'audit. Les tests Python du backend vérifient les permissions et la persistance contre PostgreSQL lorsque `SOUPLAS_TEST_DATABASE=1` est défini. Les tests navigateur ne remplacent pas ces tests d'intégration.
