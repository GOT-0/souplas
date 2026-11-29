# Historique editorial et audit dans l'interface

## Revisions d'une publication

Dans `/redaction/publications/{id}`, les sections « Revisions conservees » et
« Journal editorial » affichent chacune dix entrees par page. Une revision
precise montre ses traductions et medias, et compare chaque langue avec la
version courante. Le contenu est rendu comme du texte.

La restauration demande `publications.restore` **et** `publications.write`, un
statut `draft` ou `changes_requested`, et un motif. Elle transmet la version
courante comme `expected_version`. Le service FastAPI controle a nouveau les
droits, le statut, la version et la disponibilite des slugs et medias, puis cree
un nouvel instantane et un evenement dans une transaction. Une version perimee
ou un slug indisponible produit un conflit sans modification partielle.

## Journal d'audit

`/redaction/administration/audit` exige `audit.read`. On peut filtrer par
domaine, identifiant d'entite, identifiant d'acteur et deux dates. La plage
explicite couvre au plus 31 jours calendaires ; sans dates, l'API retient les
sept derniers jours. Les dates du formulaire sont envoyees en UTC, du debut
de la premiere journee a la fin de la derniere. La liste est paginee par vingt.
Les UUID et dates invalides sont signales dans la page avant l'appel. L'API
revérifie les droits et les filtres. Les evenements exposes ne contiennent ni
texte, ni motif, ni email, ni jeton.

## Verification manuelle

1. Se connecter avec un compte de redaction ayant `publications.read` et ouvrir
   une publication possedant plusieurs versions.
2. Parcourir les revisions, ouvrir une ancienne version et comparer ses langues
   et medias au contenu courant.
3. Avec les droits de restauration et un brouillon, saisir un motif et restaurer.
   Verifier que la version augmente et que l'ancienne version reste consultable.
4. Avec un compte sans `publications.restore`, verifier l'absence du formulaire.
5. Avec `audit.read`, filtrer par domaine, entite, acteur et plage de dates,
   parcourir les pages, puis essayer un UUID ou une plage invalide.

Test navigateur local : `Set-Location web; npm.cmd run test:editorial-history`.
