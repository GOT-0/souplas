# Refonte éditoriale SouPlas — dossier de validation

## Audit de départ

- La navigation mobile occupait plusieurs lignes avant le contenu et ne proposait pas de menu compact.
- Le rouge couvrait tout le footer et les visuels de remplacement, ce qui affaiblissait la hiérarchie des articles.
- Les titres, cartes, formulaires et pages de compte utilisaient des styles hétérogènes.
- Les grands aplats, bordures et ombres détournaient l'attention de la lecture.

## Changements réalisés

- Palette commune : noir `#111111`, blanc, surface `#F8F8F8`, gris `#666666`, séparateurs `#E5E5E5`, rouge `#BD0717` limité aux accents et actions.
- Titres éditoriaux en Georgia, interface en Arial ; largeur et interlignage adaptés aux articles longs.
- Header compact, logo conservé dans ses proportions, menu mobile avec état accessible et fermeture par Échap ou par navigation.
- Accueil, listes, rubriques, pages thématiques, actualités géographiques, article, newsletter, publicité et pages institutionnelles harmonisés.
- Footer noir, colonnes alignées et liens institutionnels conservés.
- Connexion, inscription, récupération, profil et paramètres alignés sur l'identité publique, sans changement d'authentification ou de permissions.
- Métadonnées de rubrique affichées dans les cartes d'accueil lorsque l'API les fournit.

Les titres, textes et photographies visibles dans les captures ci-dessous proviennent exclusivement des données de test de `web/tests/smoke.mjs`. Aucun article ni média fictif n'a été ajouté au site.

## Captures de comparaison

| Vue | Avant | Après |
| --- | --- | --- |
| Accueil mobile, 390 px | [Capture avant](avant-accueil-mobile.png) | [Capture après](apres-accueil-mobile.png) |
| Article mobile, 390 px | [Capture avant](avant-article-mobile.png) | [Capture après](apres-article-mobile.png) |

Autres vues : [accueil ordinateur](apres-accueil-desktop.png), [menu ouvert à 320 px](menu-320.png).

## Vérifications

- `npm run build` : réussi, vérification TypeScript incluse.
- `npm run test:smoke` : réussi. Parcours de navigation, langues FR/HT/EN, recherche, article, commentaires, pages institutionnelles, 404, états vides et indisponibilité API.
- Absence de débordement horizontal vérifiée sur 11 routes à 320, 360, 375, 390, 414, 768, 1024, 1280, 1440 et 1920 px, plus le mode paysage à 844 × 390 px.
- Menu mobile : cible tactile de 46 × 46 px, ouverture, sous-menu, changement de page et fermeture par Échap vérifiés.
- `uv run ruff check .` et `uv run mypy src` : réussis.
- `uv run pytest --basetemp .pytest-tmp -q --maxfail=1` : réussi. Les tests qui nécessitent PostgreSQL sont ignorés localement sans `SOUPLAS_TEST_DATABASE=1` ; le workflow de pull request les exécute avec son service PostgreSQL.

## Validation et publication

Le travail reste sur la branche `refonte-editoriale`. Le workflow de déploiement ne publie que les pushes sur `main`. La fusion et le déploiement de cette refonte attendent la validation visuelle et les vérifications CI.
