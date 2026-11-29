# Publications multilingues et revisions

Ce module permet a l'equipe editoriale de preparer des publications en brouillon.
Il couvre le texte en francais (`fr`), creole haitien (`ht`) et anglais (`en`),
les slugs, les revisions, leur restauration, la validation et la mise en ligne.
Les traductions sont saisies
par l'equipe ; aucun service de traduction automatique n'est appele.

## Permissions et origine

| Permission | Reporter / Lecteur | Editeur | Administrateur |
|---|---|---|---|
| `publications.read` | Non | Oui | Oui |
| `publications.write` | Non | Oui | Oui |
| `publications.restore` | Non | Oui | Oui |
| `publications.submit` | Non | Oui | Oui |
| `publications.review` | Non | Oui | Oui |
| `publications.reopen` | Non | Oui | Oui |
| `publications.publish` | Non | Non | Oui |
| `publications.withdraw` | Non | Non | Oui |

Les routes `/api/v1/editorial` exigent une session valide et les permissions correspondantes.
Les comptes suspendus, sessions expirees/revoquees et roles revoques sont refuses.
Les privileges sont relus en base a chaque operation.

Creer une publication exige `publications.write` et `reporting.read_all`.
Restaurer exige `publications.restore` et `publications.write`. Les autres
consultations exigent `publications.read`, les modifications `publications.write`.

Une publication provient obligatoirement d'un rapport accepte et de son instantane
accepte conserve. Le couple `source_report_id` / `source_report_version` est fixe
lors de la creation, verifie par une cle etrangere composite et protege contre
les modifications. Le createur, la date de creation et la langue originale
sont egalement conserves. Le MVP autorise une publication par rapport.

Le texte de la publication est fourni explicitement par l'editeur. Les notes et
sources du rapport ne sont pas copiees dans les publications ni leurs revisions.
Le rapport initial et ses versions restent intacts.

## Classement pour les pages publiques

Une publication porte un périmètre géographique (`regional` ou `national`), une
catégorie principale et zéro à cinq sujets associés. Les identifiants restent
stables quelle que soit la langue ; les libellés sont traduits dans le site.
Catégories régionales : `vie-locale`, `economie`, `societe`, `culture`, `sport`,
`institutions`. Catégories nationales : `politique`, `economie`, `societe`.
Sujets : `environnement`, `sante`, `education`, `initiatives-citoyennes` et
`faits-marquants`. Ce dernier est réservé au périmètre national et représente
une sélection éditoriale, pas une catégorie permanente.

Le formulaire de création demande le classement ; `PUT /publications/{id}/taxonomy`
permet de le modifier sur un brouillon ou un article en corrections, avec
`expected_version` et la permission `publications.write`. La modification
produit une révision et une trace d'audit. La restauration d'une révision
restaure également son classement. La liste publique filtre toujours
l'instantané de la version publiée : une modification de brouillon ne change
pas les rubriques visibles avant validation et nouvelle publication.

La migration `0013_publication_taxonomy` laisse les anciennes publications
sans classement afin de ne pas leur attribuer arbitrairement une catégorie.
Elles restent accessibles sur l'accueil et à leur URL actuelle. Pour les
classer, rouvrir l'article selon le parcours éditorial existant, renseigner le
classement, puis le soumettre, l'approuver et le publier à nouveau.

## Contenus et versions

Chaque langue a son propre titre, resume (`excerpt`), corps de texte et slug.
Une seule variante par langue est autorisee dans une publication. Un slug est
unique dans sa langue sur l'ensemble des publications : le meme slug peut etre
utilise dans deux langues differentes.

Un slug contient 1 a 160 caracteres, uniquement des lettres ASCII minuscules,
chiffres et groupes separes par des tirets. Les titres sont limites a 200
caracteres, les resumes a 2000 et les corps a 100000 ; les textes vides sont refuses.
Le contenu est du texte, sans traitement HTML. Le client qui l'affiche doit le
rendre comme du texte et ne pas l'injecter comme HTML.

La publication porte un numero de version global. Chaque ajout, modification
ou restauration incremente ce numero, conserve un instantane de toutes les
langues et ajoute une trace d'audit avec acteur, operation et date. Modifier
deux langues successivement necessite d'utiliser le nouveau numero de version
renvoye par la premiere operation.

Une restauration remplace l'ensemble des traductions courantes par celles de
l'ancienne revision. Elle exige un motif et cree une nouvelle version ; elle
ne supprime aucune revision anterieure. Les langues ajoutees apres la revision
restauree restent consultables dans l'historique et peuvent etre restaurees
ulterieurement. Les createurs initiaux des traductions sont conserves ; l'auteur
de la restauration devient leur dernier modificateur.

Si un ancien slug a depuis ete reserve par une autre publication, la restauration
renvoie `409` et toute l'operation est annulee. Aucun texte ou historique courant
n'est partiellement remplace.

## Routes

Prefixe : `/api/v1/editorial`. Swagger : <http://127.0.0.1:8000/docs>.
Utiliser `Authorization: Bearer <jeton de session>`.

| Methode | Route | Operation |
|---|---|---|
| GET / POST | `/publications` | Lister / creer |
| GET | `/publications/{id}` | Consulter toutes les traductions courantes |
| PUT | `/publications/{id}/taxonomy` | Classer un brouillon et créer une révision |
| POST | `/publications/{id}/translations` | Ajouter une langue |
| GET / PUT | `/publications/{id}/translations/{language}` | Consulter / modifier une langue |
| GET | `/publications/{id}/revisions` | Liste des instantanes |
| GET | `/publications/{id}/revisions/{version}` | Consulter une revision precise |
| GET | `/publications/{id}/events` | Journal des modifications |
| POST | `/publications/{id}/restore` | Restaurer un instantane complet |
| POST | `/publications/{id}/submit` | Soumettre a la relecture |
| POST | `/publications/{id}/review` | Approuver ou demander des corrections |
| POST | `/publications/{id}/publish` | Mettre en ligne la revision approuvee |
| POST | `/publications/{id}/reopen` | Rouvrir pour correction, avec motif |
| POST | `/publications/{id}/withdraw` | Retirer de la consultation publique, avec motif |

La liste accepte `language`, `source_report_id`, `status`, `limit` (1 a 100, 20 par defaut)
et `offset` (0 par defaut). Elle renvoie des metadonnees et les langues disponibles,
sans charger les corps des articles. Les listes de revisions et d'evenements
acceptent `limit` et `offset`, triees par numero de version.

Les modifications exigent `expected_version`, le numero courant obtenu par
consultation. Une version depassee renvoie `409`. Un slug deja reserve renvoie
egalement `409`, une ressource introuvable `404`, une permission manquante `403`,
une session invalide `401` et une entree invalide `422`. Les champs inconnus,
y compris auteur ou statut fournis par le client, sont refuses.

### Exemple de parcours

Creer depuis un rapport accepte :

```json
{
  "source_report_id": "UUID_DU_RAPPORT_ACCEPTE",
  "language": "fr",
  "slug": "acces-a-leau",
  "title": "Acces a l'eau dans la commune",
  "excerpt": "Les resultats de notre enquete locale.",
  "body": "Texte de l'article prepare par l'equipe editoriale."
}
```

Ajouter la variante creole :

```json
{
  "expected_version": 1,
  "language": "ht",
  "slug": "akse-ak-dlo",
  "title": "Akse ak dlo nan komin nan",
  "excerpt": "Rezilta anket lokal nou an.",
  "body": "Atik la an kreyol ayisyen.",
  "reason": "Ajout de la version creole"
}
```

Modifier une langue avec `PUT` : renvoyer son slug, titre, resume et texte complet,
ainsi que `expected_version` ; le motif `reason` est optionnel. La langue est
determinee par le chemin de la route.

Restaurer une revision precedente :

```json
{"expected_version": 3, "revision_version": 2, "reason": "Retour au texte bilingue relu"}
```

## Conservation et base

La migration `0005_publications_revisions` ajoute quatre tables :

- `editorial_publications` : origine, langue originale et version globale ;
- `editorial_translations` : contenus courants de chaque langue ;
- `editorial_revisions` : instantanes complets des publications ;
- `editorial_events` : audit des creations, modifications et restaurations.

Des triggers PostgreSQL interdisent la modification et la suppression des
revisions et du journal. Chaque evenement reference une revision existante.
Les changements de contenu, de version, d'instantane et d'audit sont atomiques.
Les verrous sur le compte et la publication serialisent les operations ; la
creation suit aussi l'ordre proposition puis rapport du module reporters.

La migration `0006_editorial_workflow` ajoute les acteurs de soumission et
d'approbation, la revision publiee et sa date, ainsi que `editorial_live_translations`.
Cette table contient uniquement les traductions effectivement mises en ligne.
Une cle etrangere reference leur revision, et un trigger exige que le contenu
corresponde exactement a une traduction d'un instantane approuve.

Aucune route de suppression n'est exposee. Le downgrade refuse de retirer les
donnees et decisions existantes. Les migrations preservent le catalogue RBAC
et les attributions existantes.

## Validation et mise en ligne

| Operation | Etat requis | Etat obtenu |
|---|---|---|
| Soumission | `draft`, `changes_requested` | `submitted` |
| Approbation | `submitted` | `approved` |
| Demande de corrections | `submitted` | `changes_requested` |
| Mise en ligne | `approved` | `published` |
| Reouverture | `approved`, `published`, `withdrawn` | `draft` |
| Retrait | Une revision est actuellement en ligne | `withdrawn` |

Chaque transition incremente la version, conserve un instantane et journalise
la decision dans la meme transaction. Une version depassee renvoie `409`.
Le redacteur, le soumetteur et toute personne ayant contribue au texte dans
l'historique ne peuvent pas relire ce meme article, meme avec le role administrateur.
Le role `super_admin` peut relire sa propre contribution ; cette exception est inscrite dans
l'evenement d'audit et conserve la revision editoriale. Les autres roles doivent prevoir
un autre editeur ou administrateur pour la relecture.

Seuls `draft` et `changes_requested` acceptent les modifications ou restaurations.
Une modification apres une demande de corrections repasse en `draft` et exige
une nouvelle soumission. Une reouverture annule l'approbation courante.

Apres creation d'un article a la version 1, l'editeur soumet avec :

```json
{"expected_version": 1}
```

Un autre editeur ou administrateur approuve avec :

```json
{"expected_version": 2, "decision": "approve"}
```

Ou demande des corrections avec un motif obligatoire :

```json
{"expected_version": 2, "decision": "request_changes", "reason": "Verifier le titre"}
```

Sans motif, cette decision est refusee avec `409`. Les motifs vides sont refuses
avec `422`. L'administrateur met ensuite en ligne avec `{"expected_version": 3}`.
La version globale devient 4 ; `published_version` reference l'instantane approuve 3.
`reopen` et `withdraw` exigent `expected_version` et un `reason` non vide.

La consultation publique utilise une copie de l'instantane approuve. Rouvrir,
modifier ou restaurer l'article conserve l'ancienne version en ligne jusqu'a
la nouvelle approbation et publication. Le retrait masque immediatement toutes
les langues et conserve l'historique. Republier apres retrait exige une nouvelle
soumission et approbation.

Un ancien slug reste reserve dans la consultation publique tant que sa version
reste en ligne. Si une autre publication utilise ce slug dans son brouillon,
sa mise en ligne renvoie `409` et est entierement annulee.

## Consultation publique

Ces routes ne necessitent pas de session :

- `GET /api/v1/publications?language=fr&limit=20&offset=0` : resumes des articles
  en ligne, par date de mise en ligne decroissante ; `language` accepte fr/ht/en ;
- `GET /api/v1/publications/{language}/{slug}` : texte de la traduction en ligne,
  ou `404` si elle est absente ou retiree.

Le detail contient aussi `media`, les images de la revision approuvee avec
leurs legendes, textes alternatifs, credits et URL. Les associations et fichiers
sont decrits dans [MEDIA.md](MEDIA.md).

Les reponses exposent seulement l'identifiant de publication, la langue, le
slug, le titre, le resume, la date de mise en ligne et, pour le detail, le texte.
Les acteurs, rapports, sources, notes internes, revisions et decisions restent
prives. Les brouillons et articles simplement approuves ne sont pas exposes.
Les reponses portent `Cache-Control: no-store` pour ne pas conserver une version
retiree dans le cache HTTP du client. Cette etape fournit l'API publique ; aucune
interface web de lecture n'est encore construite.

## Verification

```powershell
uv run alembic upgrade head
uv run alembic current
uv run alembic check
uv run ruff check .
uv run mypy src
$env:SOUPLAS_TEST_DATABASE = "1"
uv run pytest
Remove-Item Env:SOUPLAS_TEST_DATABASE
docker compose exec db psql -U souplas -d souplas -c '\dt editorial_*'
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health/ready
Invoke-RestMethod http://127.0.0.1:8000/api/v1/publications
```

Les tests de domaine et HTTP utilisent les migrations reelles dans des schemas
temporaires annules apres chaque test. Ils ne creent aucun compte ni article
de demonstration dans les tables publiques du projet.
