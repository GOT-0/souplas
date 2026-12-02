# Pages publiques de SouPlas

Le site Next.js dans `web/` lit l'API FastAPI ; PostgreSQL reste accessible uniquement par le
backend. Les pages affichent les articles réellement enregistrés, approuvés et publiés dans la
langue demandée. Les brouillons, les publications retirées et les traductions non publiées
n'apparaissent pas. Aucun mode de démonstration ni contenu de remplacement n'est disponible.

| URL | Source et fonction |
|---|---|
| `/fr`, `/ht`, `/en` | Accueil et pagination depuis `GET /api/v1/publications` |
| `/{lang}/articles` | Liste des publications et recherche depuis `GET /api/v1/publications/search` |
| `/{lang}/rubriques/{rubric}` | Articles publiés de la rubrique |
| `/{lang}/themes/{theme}` | Articles publiés du thème |
| `/{lang}/themes/{theme}/{section}` | Articles publiés de la section |
| `/{lang}/articles/{slug}` | Texte, médias, commentaires, mentions J’aime et partage |
| `/{lang}/commentaires` | Liste des articles dont les commentaires sont consultables |
| `/{lang}/informations/a-propos` | Présentation de SouPlas, de son approche et de ses valeurs |
| `/{lang}/informations/contact` | Contacter la rédaction, signaler une erreur et proposer une information |
| `/{lang}/informations/mentions-legales` | Éditeur, propriété intellectuelle et responsabilité |
| `/{lang}/informations/confidentialite` | Données personnelles, cookies, sécurité et droits |

Les pages institutionnelles utilisent le texte français fourni par la rédaction. Les URL `/ht` et
`/en` affichent un avis indiquant que ce texte n'est pas encore traduit. Avant publication,
compléter les adresses e-mail de la rédaction (générale, corrections, sources, partenariats et
droits relatifs aux données), l'adresse postale, le téléphone, les liens sociaux, l'URL publique,
les coordonnées de l'hébergeur et la durée de conservation des données de navigation. Vérifier
également les traitements de données décrits dans la politique avec les fonctions réellement
activées sur le site.

Une liste vide affiche un état vide traduit, tout en conservant l'en-tête, la navigation et la
newsletter. Une API indisponible affiche un message d'erreur distinct. Un article absent renvoie
une page 404. Les médias affichés proviennent exclusivement de la bibliothèque liée à la version
publiée. Les cartes sans image utilisent le monogramme SouPlas comme élément de mise en page.

Les thèmes **Régions**, **Haïti** et **Grands enjeux** filtrent les données de taxonomie de la
version publiée. Une publication régionale liée au sujet « Santé » peut apparaître à la fois dans
« Régions » et « Grands enjeux / Santé ». Les traductions absentes restent absentes des listes de
leur langue. Le changement de langue dans l'en-tête ramène à l'accueil de la langue choisie.

Sous un article publié, seuls les commentaires approuvés sont visibles par tous. Un compte
connecté ayant les permissions nécessaires peut commenter, répondre, signaler et aimer. Une
seule mention J’aime active est comptée par compte et publication, toutes langues confondues.
Le lien de connexion peut ramener le lecteur à l'article demandé. Les liens de partage utilisent
l'URL réelle de l'article affiché.

Les annonces actives sont demandées à l'API selon leur langue, emplacement et calendrier.
Les vues d'articles et les impressions d'annonces sont mesurées à l'aide de reçus anonymes.
Le navigateur demande les médias via la route Next.js `/api/v1/media/{id}/content`, qui relaie
uniquement les images publiques depuis FastAPI.

## Démarrage

Démarrez PostgreSQL et FastAPI selon le [README](../README.md). Dans un second terminal :

```powershell
Set-Location web
npm.cmd install
npm.cmd run init:session
npm.cmd run dev
```

Ouvrez <http://localhost:3000/fr>. `SOUPLAS_API_URL` pointe par défaut vers
`http://127.0.0.1:8000` depuis Next.js ; adaptez `web/.env.local` si nécessaire. Le navigateur
utilise `SOUPLAS_PUBLIC_API_URL` pour les mesures ; cette origine doit être autorisée dans
`CORS_ORIGINS` côté FastAPI. Aucun identifiant PostgreSQL n'est nécessaire dans `web/`.

Pour vérifier le rendu sans écrire en base, `npm.cmd run build` puis `npm.cmd run test:smoke`
utilisent une API de test temporaire. Les données de ce test ne sont jamais affichées par le
site lorsqu'il fonctionne normalement. Les tests `test:reader` et `test:workspace` vérifient les
parcours de compte et de rédaction avec des réponses API simulées.

## Direction visuelle

L'accueil conserve l'organisation magazine : bande supérieure, logo, article principal, brèves,
nouvelles en colonnes et sélection d'articles. La couleur de marque est `#bd0717`. Les images
proviennent des médias des publications ; le logo se trouve dans
`web/public/brand/souplas-wordmark-red.png`.
