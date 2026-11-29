# Authentification SouPlas

FastAPI gère les comptes, les sessions et les permissions. L'inscription publique crée
uniquement un compte lecteur actif. Le nom complet, l'adresse email, le mot de passe et sa
confirmation sont les seuls champs visibles. Le lecteur peut se connecter immédiatement avec
son email et son mot de passe. Si SMTP est configuré, un lien facultatif permet aussi de vérifier
l'adresse. Les anciens comptes encore en attente peuvent être vérifiés par ce lien ou activés par
un administrateur ; leur historique est conservé.

La connexion de tous les rôles utilise l'email et le mot de passe uniquement. Une session ne
requiert plus de code TOTP, y compris si une MFA avait été configurée auparavant. Les colonnes,
secrets chiffrés et événements MFA existants sont conservés pour éviter toute perte de données.
Les anciennes routes d'inscription MFA restent disponibles pour compatibilité, sans donner de
permissions supplémentaires. L'interface ne propose plus cette étape.

## Premier administrateur et promotion

Sur une installation sans administrateur, depuis la racine du projet et dans un terminal
interactif :

```powershell
uv run python scripts/configure_auth.py
uv run alembic upgrade head
uv run python -m souplas.cli create-admin
```

La commande demande l'email, le nom et le mot de passe avec une saisie masquée. Ne placez pas
le mot de passe dans la ligne de commande. Si la confirmation du mot de passe ne fonctionne pas
dans le terminal Windows, utilisez `uv run python -m souplas.cli create-admin --single-prompt`.
Cette opération refuse de créer un second administrateur ou d'utiliser une adresse déjà inscrite.
Elle est journalisée et n'est pas accessible par une route publique.

Pour promouvoir le compte administrateur existant en `super_admin`, après la migration :

```powershell
uv run python -m souplas.cli promote-super-admin
```

La commande demande l'email et le mot de passe actuel dans un terminal interactif ; le mot de
passe est masqué. Elle vérifie le rôle `admin` actif et refuse une seconde promotion initiale.
Elle n'est pas exposée sur une route publique. Après connexion, le super administrateur dispose
de toutes les permissions et peut attribuer ce rôle à d'autres comptes depuis l'équipe.

Si un administrateur existe déjà, connectez-vous avec ce compte à `/compte/connexion`, ouvrez
`/redaction/equipe`, recherchez le compte cible et attribuez le rôle `admin`, `editor` ou
`reporter`. Cette attribution exige la permission `roles.assign` et laisse une trace d'audit.
L'inscription publique ne peut jamais accorder ces rôles.

La création d'un article suppose d'abord un rapport accepté. Un reporter prépare une proposition
et un rapport, un éditeur accepte le rapport, puis un compte autorisé crée et soumet la
publication. La relecture doit être faite par une autre personne que le créateur ou le
contributeur, sauf pour un `super_admin` : sa validation personnelle est autorisée et auditée.
La mise en ligne exige `publications.publish`. Voir [le workflow éditorial](EDITORIAL.md).

## Récupération du mot de passe et SMTP

`POST /api/v1/auth/forgot-password` crée une demande générique, sans révéler l'existence du
compte. Le lien de réinitialisation envoyé par email porte un jeton aléatoire dans le fragment
de l'URL. Seule son empreinte est stockée en base ; le message en attente est chiffré. Le lien
expire après 30 minutes et ne sert qu'une fois. La réinitialisation révoque toutes les sessions.

Configurez `SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURITY`, `SMTP_USERNAME`, `SMTP_PASSWORD` et
`SMTP_FROM` dans le fichier `.env` existant. Le [guide des emails](EMAILS_TRANSACTIONNELS.md)
décrit le worker et Mailpit en local. Après configuration, démarrez le worker :

```powershell
uv run python -m souplas.cli mail-worker
```

Sans SMTP, l'inscription et la connexion restent possibles, mais les liens de vérification et
de récupération ne peuvent pas être remis. Conservez la valeur existante de
`AUTH_ENCRYPTION_KEY` : elle protège les emails en attente et les anciens secrets MFA.

## Sécurité et routes

Les mots de passe sont hachés avec Argon2id. Les jetons de session sont opaques, aléatoires et
stockés uniquement sous forme d'empreintes. Le jeton d'accès dure 15 minutes par défaut et
le renouvellement expire au plus tard après 14 jours. Le renouvellement tourne les jetons et
une réutilisation révoque la famille de sessions. Les permissions et l'état du compte sont relus
pour chaque opération. Les requêtes d'authentification sont limitées par IP et les essais de
connexion par adresse email. Les changements de rôle et de statut sont transactionnels et
audités.

| Route sous `/api/v1` | Comportement |
|---|---|
| `POST /auth/register` | Crée un lecteur actif ; réponse générique `202` ; email de vérification facultatif |
| `POST /auth/login` | Email et mot de passe ; retourne les jetons de session |
| `POST /auth/refresh` | Tourne les jetons de session |
| `POST /auth/logout` | Révoque la famille de sessions |
| `GET /auth/me` | Renvoie les permissions effectives de l'utilisateur connecté |
| `POST /auth/forgot-password` | Demande un lien de réinitialisation par email |
| `POST /auth/reset-password` | Consomme le jeton, change le mot de passe et révoque les sessions |
| `POST /auth/verify-email` | Vérifie facultativement une adresse email |
| `POST /identity/users/{id}/roles` | Attribue un rôle avec `roles.assign` |
| `POST /identity/users/{id}/roles/revoke` | Révoque un rôle avec `roles.revoke` |

Swagger est disponible à <http://127.0.0.1:8000/docs>. HTTPS est requis en production pour
transmettre les identifiants et les jetons.

## Vérification

```powershell
uv run ruff check .
uv run mypy src
uv run pytest
```

Les tests PostgreSQL demandent `SOUPLAS_TEST_DATABASE=1`. Ils exécutent les migrations dans
un schéma temporaire et annulent leurs changements en fin de test. Ils ne créent aucun compte
administrateur persistant et n'envoient aucun email réel.
