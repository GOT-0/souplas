# Déploiement de SOUPLAS en production

## 1. Infrastructure

- Serveur : got-server
- Fournisseur : Contabo
- Système : Ubuntu 24.04 LTS
- Gestion des conteneurs : Docker Compose
- Reverse proxy central : Caddy
- Domaine prévu : souplas.ht

## 2. Architecture applicative

- Frontend : Next.js
- Backend : FastAPI
- Base de données : PostgreSQL 17
- Migrations : Alembic
- Messagerie : Mail Worker et SMTP
- HTTPS : Caddy

Seul Caddy publie les ports TCP 80 et 443.
Les ports PostgreSQL, FastAPI et Next.js
ne sont pas directement exposés sur Internet.

## 3. Organisation des répertoires

    /opt/got/
    ├── apps/
    │   └── souplas/
    ├── infrastructure/
    │   └── caddy/
    │       ├── compose.yaml
    │       ├── Caddyfile
    │       └── sites/
    │           └── souplas.caddy
    ├── backups/
    └── scripts/

## 4. Réseau Docker

Le réseau externe got-proxy permet à Caddy
de communiquer avec les services SOUPLAS.

Création initiale, si le réseau est absent :

    sudo docker network create --driver bridge got-proxy

Vérification du sous-réseau :

    sudo docker network inspect got-proxy

PostgreSQL reste sur le réseau applicatif dédié.

Le réseau got-proxy doit être réservé aux
conteneurs de confiance.

## 5. Configuration des variables d'environnement

Le fichier .env.production.example constitue
le modèle de configuration.

Les véritables secrets sont conservés dans
.env.production avec les permissions 600.

Paramètres obligatoires :

- SOUPLAS_DOMAIN
- POSTGRES_PASSWORD
- DATABASE_URL_DOCKER
- AUTH_ENCRYPTION_KEY
- WEB_SESSION_KEY
- SOUPLAS_PROXY_TRUST_CIDR

Le service web déduit `SOUPLAS_PUBLIC_BASE_URL` de `SOUPLAS_DOMAIN` dans
`compose.prod.yaml`. Cette origine HTTPS est utilisée pour les redirections
après renouvellement de session ; elle ne doit jamais être une adresse interne
comme `0.0.0.0:3000`.

Ne jamais versionner les véritables secrets.

Conserver les clés cryptographiques après
l'initialisation de l'application.

## 6. Initialisation de la production

Deux scénarios sont possibles :

- Installation neuve.
- Transfert de la base et des médias existants.

En cas de transfert, conserver la clé
AUTH_ENCRYPTION_KEY de la base source.

Restaurer les données dans une base vide avant
de démarrer FastAPI et Next.js.

Ne jamais restaurer une sauvegarde sur une base
existante sans procédure de migration adaptée.

## 7. Démarrage de SOUPLAS

    cd /opt/got/apps/souplas

Valider la configuration :

    sudo docker compose --env-file .env.production -f compose.prod.yaml config --quiet

Construire les images et démarrer les services :

    sudo docker compose --env-file .env.production -f compose.prod.yaml up -d --build

Vérifier leur état :

    sudo docker compose --env-file .env.production -f compose.prod.yaml ps -a

## 8. Création du premier administrateur

Pour une installation neuve uniquement :

    sudo docker compose --env-file .env.production -f compose.prod.yaml exec api python -m souplas.cli create-admin

Promotion initiale en super administrateur :

    sudo docker compose --env-file .env.production -f compose.prod.yaml exec api python -m souplas.cli promote-super-admin

## 9. Reverse proxy central

Le fichier deploy/Caddyfile du dépôt constitue
le modèle de routage SOUPLAS.

La configuration effective est installée dans :

    /opt/got/infrastructure/caddy/sites/souplas.caddy

Caddy utilise les alias Docker suivants :

- souplas-web:3000
- souplas-api:8000

Valider Caddy :

    cd /opt/got/infrastructure/caddy

    sudo docker compose run --rm --no-deps caddy caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile

Après configuration du DNS et démarrage
des services applicatifs :

    sudo docker compose up -d

## 10. Vérifications de production

    curl -fsS https://souplas.ht/api/v1/health/ready

    curl -I https://souplas.ht/fr

Vérifier également :

- Certificat HTTPS
- Authentification
- Permissions
- Publication des articles
- Chargement des médias
- Commentaires et interactions
- Emails transactionnels
- Protection des en-têtes de proxy

## 11. Mises à jour

### Déploiement automatique après un push sur `main`

Le workflow `.github/workflows/production.yml` vérifie l'API (Ruff, mypy,
migrations et pytest avec PostgreSQL 17) et le site (build Next.js et test de
navigation) sur les pull requests et les pushs vers `main`. Après un push sur
`main`, il déploie uniquement si les deux groupes de tests réussissent. Une
modification simplement enregistrée sur l'ordinateur ne déclenche rien : il
faut créer un commit et le pousser sur `main`.

Avant d'activer le déploiement, configurer dans GitHub l'environnement
`production` et les secrets suivants, sans les inscrire dans le dépôt :

| Secret | Valeur |
|---|---|
| `DEPLOY_HOST` | Adresse du VPS, actuellement `77.216.169.199` |
| `DEPLOY_USER` | Utilisateur SSH de déploiement, actuellement `lead` |
| `DEPLOY_SSH_KEY` | Clé privée d'une clé SSH dédiée au déploiement |
| `DEPLOY_KNOWN_HOSTS` | Entrée SSH du VPS, avec empreinte vérifiée séparément |

Installer la clé publique correspondante dans `~lead/.ssh/authorized_keys` sur
le VPS. Le compte `lead` doit pouvoir lire et mettre à jour
`/opt/got/apps/souplas`, faire `git fetch origin main` et lancer Docker Compose
sans invite interactive. Le clone sur le serveur doit être sur `main`, propre,
et les fichiers `.env.production` et `compose.prod.yaml` doivent être présents.
Prévoir un accès en lecture au dépôt GitHub depuis le serveur s'il est privé.
Tester l'accès SSH et un déploiement manuel avant d'activer l'automatisation.

Le script `deploy/production-update.sh` refuse un checkout modifié ou un commit
différent de celui validé par les tests. Il sauvegarde PostgreSQL, les médias et
`.env.production` dans `/opt/got/backups/souplas`, puis met à jour le code et
relance Compose. Il vérifie ensuite l'API et l'accueil public. Un échec après
une migration exige une restauration manuelle depuis la sauvegarde ; aucune
restauration automatique de données n'est tentée.

### Déploiement manuel

Les modifications sont effectuées localement,
testées puis publiées sur GitHub.

Avant chaque déploiement :

- Sauvegarder PostgreSQL.
- Sauvegarder les médias.
- Sauvegarder les secrets de manière sécurisée.
- Identifier le commit actuellement déployé.
- Prévoir une procédure de restauration.

Récupérer le nouveau code :

    cd /opt/got/apps/souplas
    git pull --ff-only

Examiner les migrations et prévoir une fenêtre
de maintenance si nécessaire.

Reconstruire et redéployer les services,
puis vérifier leur état et leurs journaux.

## 12. Sauvegardes

Les ressources critiques sont :

- Base PostgreSQL
- Répertoire var/media
- Fichier .env.production
- Configuration centrale Caddy
- Volumes persistants Caddy

Conserver des sauvegardes sécurisées hors du VPS
et tester régulièrement leur restauration.

Ne jamais utiliser docker compose down -v
sur l'environnement de production.

### Essai local de sauvegarde et restauration

Depuis la racine du dépôt, avec le service `db` démarré et la configuration de
développement habituelle :

```powershell
uv run python scripts/verify_local_backup.py
```

L'outil accepte uniquement la base locale `souplas` avec l'utilisateur
`souplas`. Il vérifie que le service Docker et la connexion configurée ciblent
le même cluster PostgreSQL. Il lit le schéma applicatif `public` dans un
instantané cohérent, produit une archive PostgreSQL au format personnalisé et
une archive des médias, puis restaure dans une nouvelle base temporaire non
servie par l'application. La base du site n'est jamais remplacée.

Les extensions et leurs versions sont recréées avant la restauration. Le schéma
`public`, déjà présent dans la base vierge, n'est pas recréé ; toutes ses tables,
données, fonctions et protections applicatives sont restaurées. Les empreintes
de lignes, colonnes, contraintes, index, fonctions, déclencheurs et séquences
sont comparées, ainsi que la tête Alembic et les fichiers médias. Une
normalisation limitée reconnaît la réécriture équivalente des tableaux de
chaînes par PostgreSQL. Les autres différences font échouer le contrôle.
Les messages de contact présents sont déchiffrés en mémoire avec la clé
existante, sans enregistrer leur texte. La base temporaire, la liste de
restauration copiée dans le conteneur et les médias extraits sont nettoyés après
l'essai.

Les archives et `manifest.json` restent dans `.tmp/backups/<horodatage>-<id>/`,
ignoré par Git. Ce répertoire contient des données privées : le conserver dans
un espace protégé et ne pas le joindre à une revue de code. Les fichiers de
configuration et les clés ne sont ni copiés ni imprimés par l'outil. Prévoir
leur sauvegarde sécurisée séparée, notamment `AUTH_ENCRYPTION_KEY` ; les
archives de données seules ne permettent pas de récupérer les secrets.

Essai réussi le 16 décembre 2026 : tête `0030_editorial_contact`, 55 tables,
1 325 lignes et 8 fichiers médias comparés après restauration. Aucun message
de contact n'était présent dans cette sauvegarde ; le parcours de réception et
de déchiffrement est couvert séparément par les tests de contact. Aucune base
temporaire de cet essai ne subsiste. Cette vérification locale ne remplace pas
l'essai des sauvegardes du VPS, de leurs propriétaires et de leurs droits.

### Ordre de livraison et reprise

1. Soumettre la branche à la revue, valider la CI et effectuer la recette
   décrite dans `EDITORIAL.md`. Relever le commit, la tête Alembic et les images
   actuellement en service ; ne fusionner et déployer qu'après validation.
2. Prévoir la fenêtre de maintenance, sauvegarder PostgreSQL, les médias et les
   secrets, puis tester la restauration de **cette sauvegarde** dans un
   environnement isolé. Confirmer que la clé permet de lire les contacts.
3. Construire le web et l'API compatibles avec le même commit. Appliquer les
   migrations successives jusqu'à `0030_editorial_contact`, puis démarrer les
   services. Vérifier `alembic current`, l'absence d'écart avec le schéma attendu
   et la disponibilité de l'API avant de rouvrir le trafic.
4. Contrôler l'accueil, un ancien article dans chaque langue disponible, les
   médias, les dates et URL, la connexion des rôles, une publication fictive
   confirmée et la réception d'un contact dans la file privée. Vérifier que les
   brouillons restent privés et que l'audience ne compte pas l'espace rédaction.
5. Si une reprise devient nécessaire après migration, arrêter les écritures et
   conserver l'état en échec pour diagnostic. Restaurer la base, les médias et
   les secrets du **même point de sauvegarde** dans un environnement de reprise,
   avec le code compatible avec sa révision ; vérifier les contrôles précédents
   avant de basculer. Les migrations de conservation refusent un retour arrière
   destructeur : ne pas tenter de supprimer les historiques pour revenir à une
   ancienne version. Les écritures postérieures au point restauré exigent une
   décision de reprise explicite.

## 13. Messagerie

Configurer les variables SMTP avec un fournisseur
de messagerie compatible TLS.

Activer le worker :

    sudo docker compose --env-file .env.production -f compose.prod.yaml --profile mail up -d mail-worker

Sans SMTP, les emails de vérification et de
récupération de compte ne peuvent pas être envoyés.

Le formulaire « Contacter la rédaction » utilise une file privée PostgreSQL,
consultable dans **Rédaction → Messages à la rédaction** par l'Admin et le Super
Admin. La réception de ces messages fonctionne sans SMTP. Un changement d'état
dans la file ne transmet pas de réponse électronique.

Pour livrer le lot contact, sauvegarder la base et la clé
`AUTH_ENCRYPTION_KEY`, appliquer `0030_editorial_contact` après les migrations
précédentes, puis démarrer l'API et le web compatibles. Conserver la même clé :
elle est nécessaire pour lire les coordonnées et les messages chiffrés, y
compris après restauration. Le retour arrière de cette migration est refusé
pour préserver les messages et leur historique.

Après déploiement, envoyer un message de contrôle identifiable depuis un article
public, vérifier sa référence de réception, le retrouver dans la file privée,
puis le marquer comme traité. Vérifier aussi qu'un compte lecteur ou rédacteur
sans `contact.read` ne peut pas ouvrir la file. Effectuer l'essai de restauration
de la sauvegarde et de la clé dans un environnement isolé, jamais sur la base en
service. Ces contrôles de production restent à effectuer lors du déploiement.
