# Pages publiques de SouPlas

Le site public est dans `web/`. Il lit l'API FastAPI ; PostgreSQL reste accessible uniquement par le backend. Next.js rend les articles côté serveur pour que le titre, le texte et les métadonnées soient présents dans le HTML.

| URL | Rôle | Source |
|---|---|---|
| `/` | Redirection vers `/fr` | Configuration Next.js |
| `/fr`, `/ht`, `/en` | Accueil, articles publiés, navigation et pagination | `GET /api/v1/publications` |
| `/{lang}/articles/{slug}` | Lecture, médias publiés et commentaires approuvés | API publications et commentaires |
| URL inconnue | Page introuvable | Next.js |

L'accueil distingue une liste vide d'une API indisponible. Un article absent répond en 404. Le changement de langue dans l'en-tête revient à l'accueil de la langue choisie, car l'API publique ne fournit pas encore les slugs des traductions d'un même article.

L'en-tête mène maintenant à la connexion. Les pages de compte et l'espace de rédaction sont décrits dans [Comptes et espace de rédaction](INTERFACES_PRIVEES.md).

## Démarrer

Depuis le dépôt, démarrer PostgreSQL et FastAPI comme indiqué dans `README.md`. Dans un second terminal :

```powershell
Set-Location web
npm.cmd install
npm.cmd run init:session
npm.cmd run dev
```

Ouvrir `http://localhost:3000`. `SOUPLAS_API_URL` pointe par défaut vers `http://127.0.0.1:8000` depuis le serveur Next.js ; adapter `web/.env.local` si l'API est ailleurs. Le navigateur demande les médias via `/api/v1/media/{id}/content`, une route Next.js qui relaie uniquement les images publiques vers FastAPI. Aucun identifiant PostgreSQL n'est nécessaire dans `web/`.

Pour voir la maquette avec des articles, ouvrir `http://localhost:3000/ht` en mode développement : si aucune publication réelle n'est disponible, dix articles et trois illustrations fictifs remplissent l'accueil. `?preview=1` force cet aperçu même si des articles réels existent; `?preview=0` affiche l'état réel. Les liens des articles fictifs mènent à leurs pages de démonstration. L'aperçu est signalé sur les pages et son formulaire newsletter est désactivé. Ces données ne sont jamais enregistrées dans PostgreSQL et ne sont jamais affichées par le build de production.

Pour tester le rendu sans toucher à PostgreSQL, exécuter `npm.cmd run build`, puis `npm.cmd run test:smoke` dans `web/`. Le test lance une API locale fictive, vérifie les parcours dans Edge et enregistre temporairement les captures dans `web/tests/.artifacts/`.

## À ajouter ensuite

- Réponses, signalements et suivi de ses commentaires dans l'interface. Le formulaire de commentaire sur un article est disponible pour les comptes déjà autorisés; la validation reste assurée par l'API et la modération existante. Le lien de connexion ramène le lecteur sur l'article après authentification.
- Confirmation email des demandes newsletter; le formulaire public enregistre déjà le consentement et laisse la demande en statut `pending` jusqu'à la configuration SMTP.
- Pages de présentation, contact et informations de confidentialité une fois leur contenu validé par l'équipe.
- Recherche, rubriques et filtres quand les données et endpoints correspondants existent.
- Enrichissement de l'espace de rédaction initial : historique des révisions, retrait et tableaux de suivi.

## Direction visuelle

La page d'accueil suit la référence magazine retenue par l'équipe : bande supérieure, logo SouPlas, article principal sur une grande photo, deux brèves superposées, nouvelles en colonnes et sélection d'articles. La couleur de marque est `#bd0717`, avec noir, blanc et gris; Candara sert de police d'interface lorsque disponible. Les photos des publications réelles proviennent uniquement de leurs médias; les trois illustrations de l'aperçu sont dans `web/public/demo/`. Le logo noir avec le « P » rouge est dans `web/public/brand/souplas-wordmark-red.png`. Sa version web est dérivée de l'image fournie dans la conversation; le fichier source officiel pourra la remplacer pour une fidélité parfaite.
