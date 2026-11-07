# Authentification SouPlas

La migration `0003_authentication` ajoute les sessions, les jetons de verification
et de reinitialisation, la MFA, les codes de secours, les quotas, les evenements
d'audit et la file d'emails chiffree. Le controle des droits reste dans les
domaines metier ; les routes utilisent une identite issue d'un jeton verifie.

## Premier administrateur

La cle de chiffrement locale a ete generee sans affichage dans `.env`.
Pour une nouvelle installation, la generer une seule fois avant de lancer l'API :

```powershell
uv run python scripts/configure_auth.py
uv run alembic upgrade head
uv run python -m souplas.cli create-admin
```

`create-admin` demande l'email, le nom et deux saisies masquees du mot de passe
dans un terminal interactif. Ne pas fournir le mot de passe dans la commande.
La procedure est reservee a l'operateur ayant acces au serveur ; elle marque
l'adresse comme verifiee et trace cette operation. Elle refuse de promouvoir
un compte deja inscrit ou de creer un autre administrateur lorsqu'une
attribution administrateur non revoquee existe. Aucun endpoint public de
creation d'administrateur n'est expose.

Une connexion du premier administrateur fournit une session de configuration
MFA de dix minutes. Les droits internes restent bloques jusqu'a sa confirmation.

## Configuration SMTP

Ajouter les valeurs du fournisseur dans le fichier `.env` existant :

```dotenv
SMTP_HOST=smtp.example.org
SMTP_PORT=587
SMTP_SECURITY=starttls
SMTP_USERNAME=compte-du-fournisseur
SMTP_PASSWORD=mot-de-passe-du-fournisseur
SMTP_FROM=no-reply@example.org
```

Pour SMTP avec TLS direct, utiliser `SMTP_SECURITY=tls` et le port 465.
Le certificat serveur est verifie. Redemarrer l'API apres une modification de
`.env` ; les variables du terminal ont priorite sur le fichier. Les services
Docker transmettent ces memes parametres a l'API.

Les emails sont places dans une file chiffree dans la transaction de la demande.
Si SMTP est configure, une tache apres la reponse HTTP tente leur livraison.
Sans configuration SMTP, ils restent en attente : aucune verification publique
n'est possible avant leur livraison. Pour envoyer ou retenter les messages :

```powershell
uv run python -m souplas.cli send-mail
```

Cette commande effectue un envoi reel. Le worker prend au plus vingt messages,
utilise un bail de deux minutes et limite chaque message a cinq tentatives.
Les messages expires sont effaces de la file ; les contenus delivres sont
egalement effaces. Seule la classe d'une erreur SMTP est conservee. Aucun
mot de passe, jeton, code MFA ou corps d'email n'est imprime par les commandes.

## Routes

Toutes les routes ci-dessous utilisent le prefixe `/api/v1`.

| Route | Entree / comportement |
|---|---|
| `POST /auth/register` | `email`, `password`, `display_name` ; lecteur en attente, email de verification ; reponse generique 202 |
| `POST /identity/users/{id}/activate` | Bearer, `users.activate`, MFA interne verifiee ; activation manuelle tracee, sans declarer l'email verifie |
| `POST /auth/verify-email` | `token` recu par email ; activation transactionnelle, 204 |
| `POST /auth/resend-verification` | `email` ; remplace le jeton precedent, reponse generique 202 |
| `POST /auth/login` | `email`, `password`, et `mfa_code` si active ; jetons d'acces et de renouvellement |
| `POST /auth/refresh` | `refresh_token` ; rotation des deux jetons |
| `POST /auth/logout` | Bearer ; revoke la famille de session, 204 |
| `GET /auth/me` | Bearer ; identite, profil propre, permissions effectives et etat MFA |
| `POST /auth/forgot-password` | `email` ; reponse generique 202 |
| `POST /auth/reset-password` | `token`, nouveau `password` ; invalide toutes les sessions, 204 |
| `POST /auth/mfa/setup` | Bearer et `password` actuel ; URI `otpauth` a importer dans une application d'authentification |
| `POST /auth/mfa/confirm` | Bearer et `code` TOTP a six chiffres ; huit codes de secours presentes une seule fois |
| `GET /identity/roles` | Bearer, `roles.read`, MFA interne verifiee |
| `GET /identity/permissions` | Bearer, `permissions.read`, MFA interne verifiee |
| `POST /identity/users/{id}/roles` | Bearer, `roles.assign`, `role_code`, MFA interne verifiee |
| `POST /identity/users/{id}/roles/revoke` | Bearer, `roles.revoke`, `role_code`, MFA interne verifiee |

Swagger : <http://127.0.0.1:8000/docs>. Les requetes de connexion sont en JSON.
Apres connexion, utiliser le bouton **Authorize** et le jeton d'acces pour les
routes protegees. Les emails contiennent un jeton a copier dans le formulaire
correspondant si SMTP est configure. Pour le parcours actuel sans SMTP,
l'administrateur active le compte en attente dans `/redaction/equipe` apres
avoir verifie l'inscription par son propre processus. Cette action ne prouve
pas la possession de l'adresse email ; `/auth/me` rapporte cet etat distinctement.

## Sessions et MFA

Les mots de passe ont de douze a cent vingt-huit caracteres et sont haches
avec Argon2id. Les jetons sont opaques, aleatoires et stockes seulement sous
forme d'empreintes SHA-256. Le jeton d'acces dure quinze minutes ; le
renouvellement a une echeance absolue de quatorze jours. Ces durees sont
configurables par `AUTH_ACCESS_MINUTES` et `AUTH_REFRESH_DAYS` dans `.env`.
La rotation ne prolonge pas l'echeance de la famille. Reutiliser un ancien
jeton de renouvellement invalide les sessions encore actives de sa famille.

Un compte en attente, suspendu, desactive, supprime ou sans verification email
ni approbation administrateur ne peut se connecter ni reutiliser une session existante. Une approbation manuelle et une verification email restent distinctes. Le statut, les
attributions actives et les permissions sont relus en base. Les erreurs de
validation ne renvoient pas les donnees saisies et les reponses d'authentification
ne sont pas mises en cache.

Les roles `admin`, `editor` et `reporter` doivent utiliser la MFA. Les lecteurs
peuvent egalement l'activer. Le secret TOTP est chiffre ; les codes deja
utilises sont refuses dans leur periode de validite. Les codes de secours
sont haches et utilisables une seule fois a la connexion a la place du TOTP.
La configuration exige le mot de passe actuel, expire apres dix minutes,
ne remplace pas une MFA deja active et invalide les autres sessions lorsqu'elle
est confirmee. Conserver les codes de secours dans un endroit protege ; leur
reutilisation n'est pas possible. La rotation d'une MFA deja active n'est pas
encore exposee dans cette premiere version.

Quotas persistants : trente requetes d'authentification par IP et par minute,
dix tentatives de connexion par adresse email en quinze minutes, dix demandes
MFA par compte en quinze minutes, et trois renvois d'email par type et par
compte en une heure. Les reponses de quota sont 429 avec `Retry-After`.

`AUTH_ENCRYPTION_KEY` protege les secrets MFA et les emails en attente. Le
script de configuration conserve la cle existante et refuse une cle invalide.
Sauvegarder cette cle avec la base, sans la publier ni la remplacer : les
donnees chiffrees ne peuvent pas etre recuperees sans elle. Les mots de passe
et jetons des comptes ne sont jamais stockes en clair. HTTPS est necessaire
pour transmettre les identifiants et jetons lors d'une mise en production.

## Verification

```powershell
uv run alembic current
uv run alembic check
uv run ruff check .
uv run mypy src
$env:SOUPLAS_TEST_DATABASE = "1"
uv run pytest
Remove-Item Env:SOUPLAS_TEST_DATABASE
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health/ready
```

Les tests d'authentification executent les migrations dans un schema temporaire
annule en fin de test. Ils ne creent pas de comptes persistants, ne remplacent
pas un administrateur reel et n'envoient aucun email reel. Les tests SMTP
simulent le fournisseur. Les evenements d'authentification sont conserves ;
le downgrade de la migration refuse de supprimer un historique d'audit existant.

References : [FastAPI et pwdlib](https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/),
[Fernet](https://cryptography.io/en/latest/fernet/), [PyOTP](https://pyauth.github.io/pyotp/).
