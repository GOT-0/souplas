# Comprendre SouPlas et savoir y travailler

Ce parcours part du projet actuel, au niveau de la migration `0010_operations`.
Depuis cet etat de reference, `0011_manual_account_activation` ajoute l'activation
manuelle et `0012_auth_mail_delivery` fiabilise la file d'authentification.
Pour les parcours email actuels, lire [Emails transactionnels](../EMAILS_TRANSACTIONNELS.md).
Son objectif est de vous permettre de trouver un comportement dans les fichiers,
d'expliquer son execution et de comprendre les donnees qu'il lit ou modifie.

Le socle comprend 81 fichiers Python d'application, 43 tables de domaine et
10 migrations. La table technique `alembic_version` s'ajoute aux 43 tables.
L'application a deja ete verifiee avec 376 tests executes, PostgreSQL active,
lors de la validation de l'etape 9. Ce nombre decrit cette validation precedente.

Nous allons apprendre par petits parcours complets. Lire chaque ligne devient
plus utile quand on connait deja sa place dans une operation concrete.
Les deux premieres lectures detaillees portent sur la connexion et la sante
du serveur ; la suivante suit une creation jusqu'a son enregistrement en base.
L'index permet ensuite de retrouver toutes les classes et fonctions du projet.
Il donne des points de navigation, pas une explication automatique de leur logique.

## Ordre de lecture

| Seance | Document | Ce que vous devez savoir expliquer a la fin |
|---|---|---|
| 1 | [Carte du projet](01_CARTE.md) | Qui recoit les requetes, qui decide, qui conserve les donnees ? |
| 2 | [Lire le Python de SouPlas](02_LIRE_LE_CODE.md) | Comprendre les notations rencontrees dans les fichiers |
| 3 | [Backend et PostgreSQL, ligne par ligne](03_BACKEND_POSTGRESQL.md) | Suivre `/health/ready` depuis HTTP jusqu'a `SELECT 1` |
| 4 | [Une operation metier complete](04_OPERATION_COMPLETE.md) | Suivre la creation d'une annonce et son historique |
| 5 | [La base, les relations et les migrations](05_BASE_ET_MIGRATIONS.md) | Relier une classe, une table, une contrainte et une migration |
| 6 et suivantes | [Lecture de tous les domaines](06_DOMAINES.md) | Expliquer les neuf etapes du MVP, module par module |
| En parallele | [Atelier et questions corrigees](07_ATELIER.md) | Observer le projet et verifier votre comprehension |

Deux repertoires de navigation accompagnent ces lectures :

- [Index des fichiers et symboles](INDEX_CODE.md) : fonctions, classes, methodes,
  routes et numeros de ligne des sources, migrations, scripts et tests.
- [Dictionnaire des 43 tables](DICTIONNAIRE_BASE.md) : colonnes, types,
  cles etrangeres, contraintes et index declares par les modeles.

## Notre methode de travail

Pour chaque seance, ouvrez le guide et les fichiers indiques cote a cote dans
VS Code. Suivez une seule operation. Dessinez son chemin sur papier, puis
expliquez-le avec vos propres mots. Faites l'exercice et consultez la correction
apres avoir cherche dans le code. Passez a la suite lorsque vous pouvez retrouver
les fichiers sans suivre mecaniquement les liens.

Pour comprendre une fonction, repondez a ces questions :

1. Qui l'appelle et avec quelles donnees ?
2. Qui fournit ses dependances, comme la session de base de donnees ?
3. Quelles validations et permissions sont exigees ?
4. Quelles tables et quels fichiers sont consultes ?
5. Quand la transaction commence-t-elle et se termine-t-elle ?
6. Quel resultat retourne-t-elle et quelles erreurs peut-elle produire ?
7. Quel test demontre ce comportement ?

Pour comprendre une ligne, identifiez d'abord son role : import, declaration,
validation, calcul, requete, ecriture, retour ou traitement d'erreur. Reformulez
ensuite ce qui changerait si elle disparaissait. Les lignes blanches et les
parentheses de continuation organisent la lecture ; elles ne sont pas des
etapes metier supplementaires.

## Premiere seance a faire maintenant

Ouvrez [01_CARTE.md](01_CARTE.md), puis
[main.py](../../src/souplas/main.py),
[api/router.py](../../src/souplas/api/router.py),
[api/routes/health.py](../../src/souplas/api/routes/health.py) et
[db/session.py](../../src/souplas/db/session.py).

Cherchez ensemble la reponse a cette question : « Quand je demande
`/api/v1/health/ready`, quel fichier choisit cette route, quel objet fait la
requete SQL, et qui ferme la session ? » La seance 3 donne la lecture detaillee.

Les liens relatifs ouvrent les vrais fichiers du depot. Les numeros de ligne
correspondent a la version examinee pour ce parcours et peuvent changer lors
de modifications futures. Dans VS Code, utilisez `Ctrl+G` pour atteindre une
ligne et la recherche de symbole pour retrouver une definition deplacee.
