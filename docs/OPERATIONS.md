# Publicite, statistiques et audit

La migration `0010_operations` ajoute `advertising_campaigns`, `advertising_events`,
`analytics_receipts` et `analytics_daily_counts`, ainsi que des index sur les
dates des historiques existants. Elle conserve les donnees et les droits deja presents.
Un retour en arriere est refuse lorsque ces nouvelles tables contiennent des donnees.

## Publicite

Les editeurs et administrateurs peuvent preparer et consulter des campagnes.
Seul un administrateur peut les activer, suspendre ou archiver. L'activation
exige une personne qui n'a jamais cree ni modifie le contenu de la campagne.
Le `super_admin` peut activer sa propre campagne ; l'evenement d'audit le signale.
Les permissions explicites sont `advertising.read`, `advertising.write` et
`advertising.manage`. Les images exigent aussi les droits de consultation des medias.
La validite de la session et les permissions sont controlees pour les comptes internes.

Une campagne contient le nom de l'annonceur, un titre, une description, une URL
HTTPS sans identifiants, requete ni fragment, une langue fr/ht/en, un emplacement
`homepage`, `article` ou `sidebar`, une priorite 0 a 100 et un calendrier avec fuseau.
Une image de la bibliotheque est facultative ; elle exige un texte alternatif.
Il n'y a pas de paiement, de budget publicitaire ni de script de suivi externe.

Routes sous `/api/v1/advertising` :

| Methode | Route | Usage |
|---|---|---|
| POST / GET | `/campaigns` | Creation / liste privee |
| GET / PUT | `/campaigns/{id}` | Consultation / remplacement du contenu |
| POST | `/campaigns/{id}/activate` | Activation independante, sauf pour `super_admin` |
| POST | `/campaigns/{id}/pause` | Suspension |
| POST | `/campaigns/{id}/archive` | Archivage definitif |
| GET | `/campaigns/{id}/events` | Versions, acteurs, motifs et instantanes prives |
| GET | `/placements/{placement}?language=fr&limit=3` | Annonces visibles sans session |

Les modifications et decisions utilisent `expected_version`. Les decisions exigent
un `reason`. Un contenu actif exige une suspension avant modification ; celle-ci
revient au brouillon et impose une nouvelle activation. Le public voit seulement
les campagnes actives dans l'intervalle `[starts_at, ends_at[`, avec un libelle
publicitaire et sans informations internes. Une annonce programmee reste invisible
avant son debut. Les conflits de version ou statut renvoient HTTP 409.

Les images d'une annonce visible passent par `/api/v1/media/{id}/content`.
Leur acces disparait quand aucune annonce visible ni aucun article publie ne les
reference. Une image liee a une campagne non archivee ne peut pas etre archivee.
Les historiques et fichiers conserves restent proteges par les droits habituels.

## Statistiques

Ces mesures comptent des actions declarees par le client. Elles ne representent
pas des visiteurs uniques ni une preuve de facturation. Les GET des articles,
annonces ou images n'incrementent aucun compteur automatiquement. L'interface
doit appeler explicitement les routes de mesure lorsqu'elle affiche le contenu.

1. Pour un article visible : POST `/api/v1/analytics/publications/{id}/receipt`
   avec `{"language":"fr"}`.
2. Pour une annonce visible : POST `/api/v1/analytics/advertisements/{id}/receipt`
   avec `{"language":"fr","expected_version":2}`.
3. Envoyer le jeton recu dans POST `/api/v1/analytics/events` avec un evenement
   `article.view`, `ad.impression` ou `ad.click`.

Un recu permet une seule action de chaque type compatible ; un nouvel envoi
renvoie `recorded: false`. Un clic exige une impression prealable. Le recu est
limite au contenu, a sa langue et a sa version. Un retrait, une republication
ou une nouvelle activation invalide les anciens recus. La reouverture d'un
article conserve sa version publique et ses recus tant qu'elle reste en ligne.

Les jetons sont uniquement haches en base. La duree est configurable par
`ANALYTICS_RECEIPT_MINUTES` (15 par defaut, 1 a 60). Aucun cookie, IP brute,
agent utilisateur, compte ou identifiant de visiteur n'est ajoute aux tables
de mesure. La limitation des demandes utilise les cles hachees du mecanisme
existant : 30 recus et 120 evenements par minute et adresse de connexion.
Les erreurs de mesure renvoient 400, 404, 409 ou 429 selon leur cause.

Les editeurs et administrateurs disposant de `analytics.read` peuvent consulter :

- GET `/api/v1/analytics/overview` : totaux par statut et langues en ligne.
- GET `/api/v1/analytics/publications` : vues par article, version, langue et jour.
- GET `/api/v1/analytics/advertisements` : impressions et clics par version et jour.

Les deux listes acceptent `start`, `end` (dates incluses), `language`, `identifier`,
`limit` et `offset`. La periode par defaut couvre 30 jours, avec un maximum de
90 jours. Les jours suivent le fuseau PostgreSQL `America/Port-au-Prince`,
y compris ses changements saisonniers. Les compteurs augmentent atomiquement
et leurs identifiants ne peuvent pas etre modifies ni leurs lignes supprimees.

La commande locale ci-dessous supprime seulement les recus expires et conserve
les compteurs. Elle peut etre planifiee par l'operateur ; aucun planificateur
automatique n'est ajoute au serveur :

```powershell
uv run python -m souplas.cli purge-analytics
```

## Audit

GET `/api/v1/audit/events` exige `audit.read`, attribue par defaut uniquement
aux administrateurs. Cette consultation reunit les evenements existants des
identites, de l'authentification, du reporting, de l'editorial, des medias,
de la communaute, de la newsletter et de la publicite. Elle ne recopie ni ne
modifie les historiques.

Filtres : `domain`, `entity_id`, `actor_id`, `start`, `end`, `limit`, `offset`.
Les dates exigent un fuseau ; la periode par defaut couvre 7 jours et le maximum
est 31 jours. Le resultat expose l'identifiant, le domaine, l'entite, l'acteur
connu, l'action, la version connue et la date. Il ne contient aucun instantane,
motif, texte, email, jeton ou details internes. Les details restent accessibles
par les routes du domaine et leurs permissions propres. Les evenements
d'authentification identifient le compte concerne ; leur acteur reste nul
lorsque la source ne le distingue pas. Les consentements publics n'ont pas
d'acteur authentifie. L'affectation et la revocation d'un role partagent
l'identifiant de leur attribution, avec deux actions distinctes.

L'interface de rédaction expose les campagnes dans `/redaction/publicite`.
Le tableau `/redaction/administration/statistiques` utilise les listes
quotidiennes et leurs filtres. Les annonces actives sont affichées sur les
pages publiques et les événements sont émis seulement après visibilité dans
le navigateur ; voir [Pages publiques](PAGES_PUBLIQUES.md).

## Verification locale

```powershell
docker compose up -d db
uv run alembic upgrade head
uv run alembic current
uv run alembic check
uv run ruff check .
uv run mypy src
$env:SOUPLAS_TEST_DATABASE = "1"
uv run pytest
Remove-Item Env:SOUPLAS_TEST_DATABASE
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health/ready
Invoke-RestMethod http://127.0.0.1:8000/api/v1/advertising/placements/homepage
```

Les tests de PostgreSQL migrent des schemas isoles, puis annulent leurs donnees.
Le schema public reste disponible sur le port 5433. La documentation HTTP
interactive est accessible sur `http://127.0.0.1:8000/docs` apres lancement
de FastAPI avec `uv run uvicorn souplas.main:app --host 127.0.0.1 --port 8000`.
