# Identites et RBAC

Le catalogue est initialise par la migration `0002_rbac_catalog`. Aucun compte
utilisateur ni administrateur n'est cree par cette migration.

## Catalogue initial

| Role | Permissions |
|---|---|
| `reader` (lecteur) | `profile.read_own`, `profile.update_own` |
| `reporter` (reporter) | `profile.read_own`, `profile.update_own` |
| `editor` (editeur) | `profile.read_own`, `profile.update_own` |
| `admin` (administrateur) | Les deux permissions de profil, `users.read`, `roles.read`, `roles.assign`, `roles.revoke`, `permissions.read` |

La migration `0004_reporters_reports` ajoute six permissions au domaine reporters.
Leurs attributions sont detaillees dans [REPORTING.md](REPORTING.md).
La migration `0005_publications_revisions` ajoute `publications.read`,
`publications.write` et `publications.restore` aux roles `editor` et `admin`.
Voir [EDITORIAL.md](EDITORIAL.md) pour les controles combines lors de la creation
et de la restauration.
Depuis `0022_editorial_release_grants`, le rédacteur soumet ses articles, l’Admin
peut relire les contributions des autres et seul le Super Admin peut publier ou retirer
un article en ligne. Un retour à la migration précédente conserve cette restriction.
La migration `0023_editorial_withdrawals` ajoute `publications.request_withdrawal`
à l’Admin et au Super Admin pour demander et suivre un retrait.
La migration `0024_homepage_selection` ajoute `homepage.manage` à l’Admin et au
Super Admin pour choisir et ordonner les titres de la une.
Les valeurs de `priority` ne creent aucun droit ni heritage implicite.
Les permissions sont exclusivement les associations explicites en base.

La migration `0016_super_admin` ajoute `super_admin.manage` et le rôle `super_admin`, avec
une attribution explicite de chaque permission du catalogue courant. Le rôle `admin` ne reçoit
pas `super_admin.manage`. Chaque nouvelle permission ajoutée ultérieurement doit être attribuée
explicitement à `super_admin` par sa migration.
La migration `0017_super_admin_reviews` conserve les contrôles de validation en base et
autorise l'exception personnelle uniquement pour ce rôle actif.

## Controle applicatif

Le domaine `souplas.domains.identity.rbac` expose `get_permissions`,
`has_permission` et `require_permission`. Les permissions de plusieurs roles
actifs sont reunies sans doublons. Un utilisateur inexistant, en attente,
suspendu, desactive, supprime ou avec `deleted_at` renseigne n'a aucun droit.
Les attributions revoquees sont ignorees. Une permission inconnue est refusee.
Les droits sont relus en base a chaque verification.

Les identifiants transmis au domaine proviennent d'une session verifiee
par l'authentification. Aucun endpoint acceptant directement un
identifiant utilisateur comme preuve d'identite n'est expose. Les permissions
`*_own` ne permettent l'acces qu'aux ressources du principal : les futurs
services de profil devront egalement verifier leur proprietaire.

## Attribution et revocation

`assign_role` exige `roles.assign` et `revoke_role` exige `roles.revoke`.
Attribuer ou révoquer `super_admin` exige aussi `super_admin.manage`. La révocation du dernier
super administrateur actif est refusée. La promotion initiale d'un administrateur existant se fait
avec `uv run python -m souplas.cli promote-super-admin`, après vérification de son mot de passe.
Chaque operation possede sa transaction si aucune n'est ouverte ; sinon elle
utilise un savepoint dans la transaction de l'appelant, qui doit la valider.
Une session dediee avec `expire_on_commit=False` permet de lire
l'attribution retournee sans requete implicite apres le commit.

Les verrous sur l'auteur et l'utilisateur cible, pris dans l'ordre des
identifiants, serialisent les changements et la revocation des droits de
l'auteur. Ses droits sont verifies de nouveau apres acquisition des verrous.
L'index unique partiel reste la garantie en base contre deux
attributions actives identiques. Une attribution en doublon, une cible ou un
role inexistant, ou une revocation sans attribution active sont refuses.

L'historique conserve `assigned_by`, `assigned_at`, `revoked_by`, `revoked_at`.
Une revocation modifie l'attribution sans la supprimer. Une reattribution cree
une nouvelle ligne. Une erreur annule la transaction.

Le premier administrateur est provisionne par la commande locale
`uv run python -m souplas.cli create-admin` ; aucune auto-attribution publique
n'est exposee. Les routes protegees exigent une session valide et la permission
correspondante. Voir [AUTHENTICATION.md](AUTHENTICATION.md).

## Migration et verification

La migration ajoute uniquement des donnees dans les tables existantes. Elle
ne remplace pas les descriptions, noms ou permissions deja presents. Une
reapplication ne cree pas de doublons. Son `downgrade` conserve volontairement
le catalogue et les attributions pour ne pas detruire des droits existants.

```powershell
uv run alembic current
uv run alembic check
docker compose exec db psql -U souplas -d souplas -c "SELECT code, name, priority FROM roles ORDER BY priority;"
docker compose exec db psql -U souplas -d souplas -c "SELECT r.code AS role, p.code AS permission FROM role_permissions rp JOIN roles r ON r.id = rp.role_id JOIN permissions p ON p.id = rp.permission_id ORDER BY r.code, p.code;"
$env:SOUPLAS_TEST_DATABASE = "1"
uv run pytest
Remove-Item Env:SOUPLAS_TEST_DATABASE
```

Les tests de base et de RBAC utilisent PostgreSQL et annulent leurs donnees de
test. Les autres tests fonctionnent sans base active.
