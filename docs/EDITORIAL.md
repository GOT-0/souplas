# Publications multilingues et revisions

Ce module permet a l'equipe editoriale de preparer des publications en brouillon.
Il couvre le texte en francais (`fr`), creole haitien (`ht`) et anglais (`en`),
les slugs, les revisions, leur restauration, la validation et la mise en ligne.
Les traductions sont saisies
par l'equipe ; aucun service de traduction automatique n'est appele.

## Permissions et origine

| Permission | Reporter / Lecteur | Rédacteur | Admin | Super Admin |
|---|---|---|---|---|
| `publications.read` | Non | Oui | Oui | Oui |
| `publications.write` | Non | Oui | Oui | Oui |
| `publications.restore` | Non | Oui | Oui | Oui |
| `publications.submit` | Non | Oui | Oui | Oui |
| `publications.review` | Non | Non | Oui | Oui |
| `publications.reopen` | Non | Oui | Oui | Oui |
| `publications.publish` | Non | Non | Non | Oui |
| `publications.withdraw` | Non | Non | Non | Oui |

Les routes `/api/v1/editorial` exigent une session valide et les permissions correspondantes.
Les comptes suspendus, sessions expirees/revoquees et roles revoques sont refuses.
Les privileges sont relus en base a chaque operation.

Depuis **Rédaction → Nouvel article**, saisissez le titre de travail et choisissez
la langue originale. **Créer le brouillon** ouvre la fiche. Vous pouvez enregistrer
le texte en plusieurs fois et retrouver la fiche dans **Publications**. Pour
soumettre l’article, enregistrez le classement géographique, la rubrique, le résumé
et le texte de la langue originale, puis ses références publiques ou une mention
adaptée au travail original. Les traductions sont validées séparément.

La création directe exige `publications.write`. La création depuis un rapport
exige aussi `reporting.read_all` et une révision acceptée. Un rapport peut être
utilisé une seule fois. Dès la création, le couple `source_report_id` /
`source_report_version` est immuable. Ses deux valeurs sont nulles pour un article
direct. Le créateur, la date de création et la langue originale sont conservés.
La consultation exige `publications.read`, et la restauration exige
`publications.restore` et `publications.write`.

Le texte de la publication est fourni explicitement par l'editeur. Les notes et
sources du rapport ne sont pas copiees dans les publications ni leurs revisions.
Le rapport initial et ses versions restent intacts.

## Classement pour les pages publiques

Un article régional requiert un département haïtien. Un article national est
rattaché à Haïti. Un article international requiert un pays étranger et peut
préciser la ville. La rédaction choisit la rubrique principale et peut ajouter
des sujets. Le classement peut être complété après la création du brouillon.

`PUT /publications/{id}/taxonomy` enregistre le classement sur un brouillon
ou un article en corrections, avec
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
caractères, les résumés à 2 000 et le corps à 100 000. Le titre est obligatoire.
Le brouillon direct peut conserver un résumé et un corps vides. En l’absence
de slug, le serveur le génère d’après le titre et ajoute un suffixe numérique
en cas de doublon dans la même langue.
Le corps historique reste du texte littéral, sans traitement HTML. Les nouvelles
versions peuvent aussi conserver un document structuré validé, décrit ci-dessous.
Aucun de ces contenus ne doit être injecté comme HTML.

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

Pour créer un brouillon direct, envoyer cette requête à `POST /api/v1/editorial/publications`.

```json
{"title": "La rentrée à Jacmel", "language": "fr"}
```

Pour créer un article depuis un rapport accepté, fournir également le rapport
et le contenu de départ.

```json
{
  "source_report_id": "UUID_DU_RAPPORT_ACCEPTE",
  "language": "fr",
  "slug": "acces-a-leau",
  "title": "Acces a l'eau dans la commune",
  "geographic_scope": "regional",
  "department_code": "HT-SE",
  "category": "societe",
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

La migration `0021_direct_article_drafts` permet les articles directs et
protège leur origine. Son retour arrière est refusé si de tels articles existent.
La migration `0022_editorial_release_grants` retire la relecture au rédacteur
et réserve la publication et le retrait effectif au Super Admin.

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
un Admin ou un Super Admin pour la relecture.

Seuls `draft` et `changes_requested` acceptent les modifications ou restaurations.
Une modification apres une demande de corrections repasse en `draft` et exige
une nouvelle soumission. Une reouverture annule l'approbation courante.

Si le contenu et le classement sont déjà complets à la version 1, le rédacteur
peut soumettre cette version.

```json
{"expected_version": 1}
```

Un Admin indépendant ou un Super Admin peut ensuite approuver la version soumise.

```json
{"expected_version": 2, "decision": "approve"}
```

Ou demande des corrections avec un motif obligatoire :

```json
{"expected_version": 2, "decision": "request_changes", "reason": "Verifier le titre"}
```

Sans motif, cette decision est refusee avec `409`. Les motifs vides sont refuses
avec `422`. Le Super Admin consulte le récapitulatif puis confirme les langues
et versions choisies. Pour l'original français approuvé en version 3 :

```json
{"expected_version": 3, "confirm_publication": true, "selections": [{"language": "fr", "approved_version": 3}]}
```
La version globale devient 4 ; `published_version` reference l'instantane approuve 3.
`reopen` et `withdraw` exigent `expected_version` et un `reason` non vide.

La consultation publique utilise une copie de l'instantane approuve. Rouvrir,
modifier ou restaurer l'article conserve l'ancienne version en ligne jusqu'a
la nouvelle approbation et publication. Le retrait masque immediatement toutes
les langues et conserve l'historique. Republier apres retrait exige une nouvelle
soumission et approbation.

L'URL d'une langue reste réservée après sa première publication, y compris pendant
une correction ou après un retrait. Une tentative de changement de slug est refusée.

## Validation indépendante des langues (migration 0026)

La migration `0026_editorial_languages` crée `editorial_translation_workflows` avec une
ligne par publication et langue. Elle reprend les états existants et les dates de
première publication prouvées par les événements. Elle ne crée aucune ligne publique.
La migration `0027_language_media_release` étend le garde en base aux médias d'une
traduction approuvée séparément. Texte et médias publics doivent correspondre à la
même révision approuvée de leur langue.
Les nouveaux droits sont `translations.read_assigned`, `translations.write_assigned`,
`translations.submit_assigned`, `translations.assign` et `translations.review`. Le rôle
`translator` peut se cumuler avec `editor`. Le libellé du rôle `editor` devient
« Rédacteur ».

La soumission de l'article original exige son classement, son résumé et son corps.
Les autres langues suivent ensuite chacune leur propre soumission et validation.
Un Admin attribue la langue avec l'identifiant du traducteur, la révision source
approuvée, des consignes facultatives et une échéance facultative. L'attribution
donne accès uniquement à la traduction et à l'original figé de référence via
`/redaction/traductions`; elle ne donne pas accès à la fiche complète, aux autres
langues ni aux révisions de l'article. La liste générale des articles d'un
Rédacteur est limitée à ses propres créations. La fiche et les révisions
appliquent la même portée. Les vues « Mes articles », « À corriger »,
« À examiner », « Traductions attribuées », « Prêts à publier », « En ligne »,
« Refusés », « Demandes de retrait » et « Archives » sont accessibles selon
les droits.

| Étape | Acteur et condition | Effet |
|---|---|---|
| Attribuer | Admin, original approuvé, traducteur actif | Révision source et consignes fixées |
| Soumettre | Traducteur attribué, résumé et corps complets | Révision soumise et audit |
| Approuver ou demander des corrections | Admin indépendant | Décision par langue et motif des corrections |
| Refuser | Admin indépendant, motif obligatoire | Sortie de la file active |
| Rouvrir un refus | Super Admin, motif obligatoire | Retour au brouillon |
| Publier une langue | Super Admin, révision approuvée | Projection publique de cette langue seulement |
| Retirer une langue | Super Admin, motif obligatoire | La langue est masquée, les autres restent visibles |

L'original suit les mêmes principes. Un refus motivé n'efface ni la contribution
ni les événements. Le Super Admin peut rouvrir un refus. Pour son propre article,
il dispose d'une publication directe **explicitement confirmée** : la transaction
conserve trois événements distincts de soumission, d'approbation personnelle
(`super_admin_override`) et de publication (`direct_exception`). La version
publiée d'une langue est sa révision approuvée propre. Publier l'anglais plus
tard, ou republier le français corrigé, conserve l'autre langue et ses médias.
Une correction reste privée jusqu'à sa validation. La première date de publication
par langue reste conservée, même après un retrait. Un slug ne peut plus changer
après cette première publication.

Nouvelles routes sous `/api/v1/editorial` :

| Méthode | Route | Usage |
|---|---|---|
| GET | `/assigned-translations` | Liste des attributions du compte |
| GET / PUT | `/assigned-translations/{id}/{language}` | Travail attribué et original de référence |
| POST | `/assigned-translations/{id}/{language}/submit` | Soumission de la langue |
| POST | `/publications/{id}/translations/{language}/assign` | Attribution par l'Admin |
| POST | `/publications/{id}/translations/{language}/review` | Approbation, corrections ou refus |
| POST | `/publications/{id}/translations/{language}/publish` | Publication par le Super Admin |
| POST | `/publications/{id}/translations/{language}/withdraw` | Retrait de cette seule langue |
| POST | `/publications/{id}/translations/{language}/reopen` | Réouverture d'un refus |
| POST | `/publications/{id}/direct-publish` | Exception personnelle confirmée du Super Admin |
| GET | `/notifications` | Tâches et décisions issues de l'audit et des demandes de retrait |

Toutes les écritures exigent `expected_version`. Le site et l'API publique lisent
les versions `LiveTranslation` et `LiveMedia` par langue. Recherche, lecteur,
sélecteur de langue, commentaires, mentions J'aime, newsletter et accès aux
médias ne supposent plus une version identique pour toutes les langues.

## Choix et confirmation de mise en ligne

Dans une fiche approuvée, le Super Admin ouvre **Mise en ligne**. Le récapitulatif
est construit depuis les instantanés approuvés, avec le titre, le résumé, la
signature publique, le classement, les médias, les références, la date
d'approbation et un lien vers chaque révision exacte. Les changements de travail
ultérieurs ne sont pas utilisés pour remplacer ces contenus. Les langues non
approuvées ne sont pas proposées.

La première mise en ligne, ainsi que la republication après un archivage global,
doivent comprendre l'original. Le Super Admin peut choisir en plus une ou deux
traductions approuvées. Après la publication de l'original, il peut mettre en
ligne une traduction seule, plusieurs traductions ou une correction de
l'original avec certaines traductions. Les langues non sélectionnées conservent
leurs projections et leurs dates publiques. Une case de confirmation est
obligatoire ; modifier le choix des langues remet cette confirmation à zéro.

Les avertissements signalent une signature ou des références historiques
manquantes, un classement incomplet et une traduction fondée sur une ancienne
version originale. Un média approuvé devenu indisponible bloque le choix de sa
langue. Le serveur recontrôle toute la sélection et verrouille ses médias avant
de remplacer une projection. Une version de fiche périmée, une révision qui
n'est plus approuvée ou une langue non admissible entraîne un refus sans
publication partielle.

Le contrat est `GET /api/v1/editorial/publications/{id}/release-plan` pour le
récapitulatif, puis `POST /api/v1/editorial/publications/{id}/publish` avec
`expected_version`, `confirm_publication: true` et de une à trois entrées
`selections`, chacune comportant `language` et `approved_version`. Les deux
opérations exigent `publications.publish` et un rôle de Super Admin actif. Les
versions approuvées sont relues dans la transaction finale ; la liste envoyée
par le client ne constitue pas une autorisation.

Exemple : l'original français approuvé en v3 et l'anglais approuvé séparément en
v6 peuvent être mis en ligne depuis la fiche v11 :

```json
{"expected_version": 11, "confirm_publication": true, "selections": [{"language": "fr", "approved_version": 3}, {"language": "en", "approved_version": 6}]}
```

L'ensemble est publié dans une transaction. Un événement de publication et une
révision globale sont conservés pour chaque langue, avec un même
`release_batch_id`, `confirmed: true` et la carte `selected_versions`. Dans cet
exemple, la fiche passe en v13 ; les versions publiques restent respectivement
v3 et v6. Si la dernière langue échoue, les projections, statuts, dates,
révisions et événements de tout le lot sont annulés.

La route dédiée `POST /publications/{id}/translations/{language}/publish`
utilise la même transaction, avec `expected_version`, `approved_version` et
`confirm_publication: true`. Les anciens appels HTTP avec seulement
`expected_version` sont désormais refusés avec `422`. La publication directe
exceptionnelle conserve son contrat `confirm_exception`, son motif et les
événements de validation personnelle du Super Admin ; son récapitulatif porte
sur la langue originale de travail.

Aucune modification de schéma n'est nécessaire : les gardes et projections par
langue des migrations `0026` à `0029` sont réutilisés. La tête reste `0030`.
Les tests de `test_release_selection.py` vérifient les instantanés, les droits,
les refus, l'ajout ultérieur d'une langue, les dates conservées, les médias et
l'annulation d'un lot après l'écriture de deux langues. Le parcours navigateur
réel `test_release_browser.py`, activé par `SOUPLAS_TEST_RELEASE_BROWSER=1`,
vérifie le choix FR/EN puis HT, la remise à zéro de la confirmation et
l'exception personnelle, sur ordinateur, tablette et téléphone.

## Gestion de la une

L’Admin et le Super Admin disposent de `homepage.manage` et ouvrent **Publications → Gérer la une**. Ils recherchent un article public par titre, en choisissent jusqu’à trois, les ordonnent, les retirent ou reviennent au mode automatique. `GET/PUT /api/v1/editorial/homepage-selection` conserve l’ordre commun et exige `expected_version` pour refuser les modifications concurrentes. Chaque changement est historisé avec son acteur et son heure. L’archivage retire l’article de cette sélection dans la même transaction.

`GET /api/v1/publications/homepage?language=fr` retourne uniquement les choix disponibles dans la langue demandée, dans leur ordre. Si aucun choix n’y est disponible, les trois articles publics les plus récents sont proposés automatiquement. La une est résolue indépendamment de la pagination des listes. Migration : `0024_homepage_selection`.

## Retrait et archivage dans la rédaction

Depuis **Publications**, ouvrir la fiche d’un article en ligne. L’Admin saisit un motif et choisit **Demander le retrait**. Le texte diffusé et la révision en préparation gardent leur état.

Le Super Admin ouvre **Publications → Demandes de retrait**. La fiche indique la version visée et la version actuellement en ligne. Il peut refuser avec un motif ou confirmer **Accepter et archiver**. Il peut aussi archiver directement depuis la fiche. L’archivage retire toutes les langues de la consultation publique et conserve la fiche dans **Publications → Archives**. Une réouverture prépare un brouillon, dont la republication passe par la validation éditoriale.

L’Admin retrouve le motif de la décision sur la fiche et dans la liste des demandes. Le journal d’audit conserve l’acteur, la date et la version de chaque opération.

| Action | Contrat sous `/api/v1/editorial` |
|---|---|
| Demander | `POST /publications/{id}/withdrawal-requests` avec `expected_version`, `reason` et un UUID `request_id` réutilisé lors d’une nouvelle tentative |
| Suivre | `GET /withdrawal-requests` avec filtres facultatifs `publication_id`, `status`, `limit` et `offset` |
| Décider | `POST /publications/{id}/withdrawal-requests/{request_id}/decision` avec `expected_version`, `decision` (`accept` ou `refuse`) et `reason` |
| Archiver directement | `POST /publications/{id}/withdraw` avec `expected_version` et `reason` |

La migration `0023_editorial_withdrawals` accorde `publications.request_withdrawal` à l’Admin et au Super Admin. Une publication accepte une seule demande en attente. En cas de conflit de version, recharger la fiche avant de décider. Un retour de migration est refusé dès qu’une demande existe, afin de conserver son historique.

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
retiree dans le cache HTTP du client. Le site Next.js utilise cette API pour
afficher les articles et la une.

## Recette manuelle, un parcours à la fois

Utiliser des articles fictifs dans l'environnement local, et des comptes
distincts Rédacteur, Admin et Super Admin. Prévoir un traducteur pour les
attributions et un lecteur pour les contrôles publics. Une personne ayant
contribué au contenu ne peut pas en assurer l'approbation indépendante ; le
compte qui relit doit donc être différent. Garder une fenêtre privée pour le
site public et noter l'identifiant, les URL, les versions et les dates du cas
test. Chaque ligne ci-dessous se réalise et se confirme avant la suivante.

| Étape | Compte et action | Résultat à vérifier |
|---|---|---|
| 1. Brouillon direct | Rédacteur : **Rédaction → Nouvel article**, titre « Recette finale SouPlas », langue FR, puis créer. Revenir aux publications et reprendre la fiche. | Le titre et la langue suffisent ; le brouillon est retrouvé, absent du site public. Une soumission sans classement, résumé, corps ou références est refusée. |
| 2. Rédaction enrichie | Compléter le classement, le résumé, le corps et les références publiques. Essayer titre, gras, liste, citation, lien et tableau ; insérer une image de la médiathèque avec alternative, légende et crédit, puis ouvrir l'aperçu. | Mise en forme et image au bon endroit ; lien utilisable, références visibles ; aucune note privée du Reporting. L'aperçu représente le contenu saisi. |
| 3. Enregistrement | Modifier le corps, attendre la sauvegarde, recharger. Enregistrer de nouveau sans modification. Ouvrir ensuite deux onglets, enregistrer dans le premier, puis modifier dans le second. | Texte conservé, pas de révision supplémentaire sans changement. Le second onglet signale le conflit et permet de récupérer la saisie ou de recharger ; il n'écrase pas silencieusement le travail du premier. |
| 4. Relecture | Rédacteur : soumettre. Autre Admin : demander une correction motivée. Rédacteur : corriger et soumettre ; Admin : approuver. Sur un autre article fictif, tester le refus motivé puis sa réouverture par le Super Admin. | États, motifs, notifications et liens cohérents. Les révisions soumises restent consultables. Le rédacteur et un Admin contributeur ne peuvent pas approuver leur propre travail. Le refus sort de la file active. |
| 5. Traductions | Admin : attribuer EN puis HT depuis l'original approuvé. Traducteur : ouvrir sa langue, compléter titre, résumé, corps et références, soumettre. Autre Admin : approuver chaque langue. | Source et version de référence visibles. Le traducteur n'altère ni l'original ni le classement et n'accède pas au travail non attribué. Chaque langue a sa décision et son historique. |
| 6. Mise en ligne choisie | Super Admin : ouvrir **Mise en ligne**, comparer titres, signatures, classement et révisions. Sélectionner FR et EN. Cocher la confirmation, modifier la sélection, puis confirmer à nouveau et publier FR/EN. | FR obligatoire à la première publication, confirmation remise à zéro après changement. FR et EN publics, HT privé. Les versions affichées correspondent aux révisions approuvées choisies. L'Admin ne peut pas publier. |
| 7. Ajout d'une langue | Super Admin : publier HT seul depuis la même fiche. Ouvrir les trois URL publiques et changer de langue depuis le lecteur. | HT devient public ; texte, URL et dates FR/EN inchangés. Chaque langue sert son texte, sa signature, ses références et ses médias approuvés. |
| 8. Correction en ligne | Rouvrir l'original, modifier le texte et la signature, vérifier le site avant validation. Soumettre, faire approuver par une autre personne, puis publier seulement FR. | Ancienne version publique pendant le travail. Après publication, même URL et première date ; « Mis à jour le » apparaît pour la modification publique FR. EN/HT conservent leurs contenus et dates ; le besoin de réexamen est signalé. |
| 9. Une et filtres | Admin : **Publications → Gérer la une**. Essayer un, deux, trois titres, changer l'ordre, rechercher un ancien titre, puis revenir au mode automatique. Tester les filtres des pages Articles, Actualités et Rubriques. | Nombre et ordre respectés ; quatrième titre indisponible. Retrouver un ancien article hors première page. Selon le périmètre : département, aucun champ géographique, ou continent/pays. Paramètres incompatibles effacés, dates validées, réinitialisation et filtres mobiles utilisables. |
| 10. Audience et réactions | Depuis le site public, ouvrir un article et une autre page ; consulter **Administration → Statistiques** puis l'audience de l'article. Ajouter une mention J'aime ou un commentaire avec le lecteur. | Compter les pages publiques et les vues d'articles séparément ; retrouver le titre, la langue et la version. Totaux et courbe cohérents avec les filtres ; J'aime/commentaires restent des compteurs distincts. Les pages privées ne créent pas de vues publiques. |
| 11. Contact | Lecteur : depuis l'article, ouvrir **Contacter la rédaction**, envoyer un message fictif identifiable et noter la référence. Admin : ouvrir **Messages à la rédaction**, le marquer traité puis le remettre à traiter. | Référence d'article préremplie, reçu affiché, même message dans la file privée, historique des états conservé. Le lecteur et le rédacteur sans droit contact ne peuvent pas ouvrir la file. Répéter dans les éditions HT et EN ; aucun email de réponse automatique n'est attendu. |
| 12. Retrait et reprise | Sur l'article fictif épinglé, Admin : demander un retrait. Super Admin : refuser avec motif, puis accepter une nouvelle demande. Consulter l'archive, rouvrir, faire valider et republier. | La demande seule laisse le texte public et épinglé. L'acceptation retire les langues publiques et l'épinglage, en conservant motifs, révisions, réactions et audience. Republication avec mêmes identifiants, URL et premières dates. |
| 13. Exception personnelle | Super Admin : créer un autre article fictif complet, lire le récapitulatif de **Publication directe exceptionnelle**, fournir un motif et confirmer. | Publication possible pour son propre article ; motif, approbation exceptionnelle et publication tracés. Sans confirmation ou motif, l'opération est refusée. |

Répéter les écrans principaux sur téléphone, tablette et ordinateur : menus,
formulaires, clavier, mise en ligne, lecture et contact. Signaler le texte exact
de toute erreur avec l'étape et le rôle utilisés. Les limites de débit du
contact se testent en dernier pour ne pas bloquer les premiers envois.
Les essais automatisés complètent cette recette pour les accès API interdits,
les conflits simultanés, la sécurité des documents et les annulations de
transactions ; ils ne dispensent pas de vérifier les comptes et données réels
de l'environnement destiné au déploiement.

## Verification

### Signature éditoriale et dates publiques (0028)

La migration `0028_signatures_public_dates` ajoute une signature à la publication
de travail et à chaque version linguistique publique. Pour un nouvel article
direct, le service propose le nom du rédacteur ; depuis un rapport accepté, il
reprend celui du reporter. La fiche distingue ces deux personnes et permet de
choisir une signature publique avec un motif. Le droit `publications.write`, la
portée de l'article et son état modifiable restent obligatoires. L'API est
`PUT /api/v1/editorial/publications/{id}/signature`, avec `expected_version`,
`signature` et `reason`.

Un changement crée une révision et l'événement `publication.signature_updated`.
La personne qui change la signature devient contributrice pour les contrôles
d'indépendance de relecture. Une sauvegarde de signature identique ne crée pas de
révision. Une restauration remet la signature de l'instantané, avec `null` pour
les anciens instantanés sans signature. Le nom choisi est figé dans la projection
publique approuvée ; renommer un profil ne modifie plus les signatures en ligne.
Le détail, la recherche, les cartes et la une utilisent tous
`author_display_name`. Une signature historique absente est signalée comme non
renseignée, sans être déduite du nom actuel d'un profil.

`first_published_at` conserve la première mise en ligne de l'article et de chaque
langue après retrait et republication. Chaque langue garde aussi
`public_updated_at` et une empreinte du contenu visible : texte, signature,
classement et médias. Une nouvelle publication ne modifie `public_updated_at`
que si ce contenu diffère de sa précédente version publique. Les corrections
privées, réactions, validations, épinglages et republications identiques ne
changent pas cette date. Publier une correction française ne modifie pas les
dates d'une traduction anglaise restée en ligne.

La migration rejoue uniquement les événements de mise en ligne et les révisions
approuvées conservées pour reconstruire ces dates. Elle ne crée aucune ligne
publique. Un test de migration isolé vérifie les articles multilingues en
correction, retirés et en brouillon, ainsi que l'absence de nouvelle publication.
La lecture affiche « Publié le » avec date et heure, et « Mis à jour le » après
un changement public. Les instants sont stockés en UTC et affichés dans
`America/Port-au-Prince`, en français, créole ou anglais. Une date initiale
indéterminée est signalée par `publication_date_is_estimated`. La localité de
l'instantané publié est visible sous le résumé lorsqu'elle est renseignée.

Les tests ciblés de `test_editorial_signature_dates.py`, le contrôle de schéma
Alembic et les scénarios web `test:workspace` et `test:smoke` vérifient ce lot.
La migration refuse un retour arrière qui supprimerait les signatures et dates :
suivre la sauvegarde et la restauration contrôlée de `DEPLOIEMENT_VPS.md`.

### Éditeur enrichi, sources publiques et reprise de saisie

La migration `0029_rich_text_references` ajoute aux traductions de travail et
publiques `body_document`, `public_references` et `references_document`. Les
documents sont des objets JSON de type `doc`, au format version 1. Le texte
`body` reste disponible pour la recherche et les clients historiques ; il est
calculé par le serveur lorsqu'un document enrichi est fourni. Les champs sont
acceptés à la création et à l'enregistrement d'une version linguistique, y
compris sur l'API des traductions attribuées. Les anciens instantanés sans ces
champs restent lisibles et restaurables.

Dans une fiche modifiable, la barre de mise en forme propose titres de niveau 2
et 3, paragraphes, gras, italique, souligné, listes, citations, liens, tableaux
simples et annuler/rétablir. Le collage retire scripts, images externes et
attributs non autorisés. Pour placer une image, choisir une ressource de la
médiathèque et renseigner son alternative et sa légende. Le crédit provient de
la ressource et ne peut pas être remplacé dans le document. La couverture reste
distincte des images insérées. L'aperçu, les révisions et la lecture publique
partagent le même rendu React explicite, sans injection de HTML. Les anciens
textes contenant des balises littérales conservent ces caractères.

Le serveur limite les types de nœuds, la taille et la profondeur des documents,
les dimensions des tableaux et les liens HTTP/HTTPS sans identifiants. Il refuse
les attributs exécutables, les URL d'images arbitraires et les médias inactifs
ou hors des droits de la personne. Un traducteur attribué peut réutiliser les
médias de sa langue et de l'original de référence figé, sans accès général à la
médiathèque. La lecture binaire correspondante passe par
`GET /api/v1/editorial/assigned-translations/{id}/{language}/media/{media_id}`,
avec contrôle de l'attribution et de la ressource.

« Sources, crédits et références » contient les mentions choisies pour le
public, avec mise en forme simple et liens. Une référence ou une mention adaptée
à un éditorial, une tribune ou un travail original est obligatoire à la
soumission de chaque langue. Les notes de vérification du Reporting restent
privées et ne sont pas copiées. Aucune reprise de source historique n'est
inventée. Les mentions publiques sont révisées, approuvées et publiées avec le
texte de leur langue. Les gardes PostgreSQL vérifient aussi ces champs dans
l'instantané approuvé. Une modification publique des sources ou de la mise en
forme entre dans l'empreinte utilisée pour la date de mise à jour.

L'enregistrement manuel et la sauvegarde automatique après 1,2 seconde de pause
utilisent tous deux `expected_version`. Une sauvegarde sans changement ne crée
pas de révision. L'écran indique les modifications en attente, la sauvegarde,
son résultat ou le conflit. La soumission et la publication directe attendent
la sauvegarde et le retour de la version serveur. En cas de conflit, comparer
les deux versions puis choisir de réappliquer la saisie ou de recharger le
serveur en conservant une copie. Une coupure réseau conserve également la
saisie. La copie de secours est limitée à l'onglet (`sessionStorage`), au compte,
à l'article et à la langue ; elle peut être récupérée après rechargement ou
téléchargée en JSON. Elle dépend de la disponibilité du stockage du navigateur
et ne remplace pas une sauvegarde serveur.

La migration conserve les projections publiques et leurs dates, et recalcule
les empreintes à partir des événements de publication probants. Elle ne publie
aucun brouillon. Son retour arrière destructeur est refusé : appliquer la
procédure de sauvegarde/restauration de `DEPLOIEMENT_VPS.md` avant déploiement.

Contrôles de ce lot : les 14 tests ciblés de `test_editorial_rich_text.py`, Ruff,
mypy, le contrôle de schéma Alembic, TypeScript et la compilation web passent.
Les assertions des scénarios web smoke, workspace, reader, editorial-history,
operations et newsletter ont réussi. Le nettoyage des connexions des serveurs
simulés a été renforcé pour éviter leur maintien en mémoire après les tests.
La suite Python générale a été interrompue avant le changement de schéma du
lot contact suivant. Le résultat obtenu ensuite et les reprises ciblées sont
consignés dans le bilan de validation ci-dessous.

### Engagement éditorial et contact rédaction (0030)

L'adresse officielle des demandes de correction, confirmée le 18 décembre 2026,
est **correction@souplas.ht**. Elle apparaît dans l'engagement sous les articles
et sur la page Contact en français, créole et anglais. Son lien `mailto:` ouvre
la messagerie du lecteur avec cette adresse comme destinataire ; l'envoi reste
à confirmer dans sa messagerie. Le formulaire du site conserve son circuit
vers la file privée **Messages à la rédaction** : il ne transfère pas
automatiquement ses messages à cette adresse. La réception dans la boîte email
reste à vérifier avec un envoi autorisé ; aucun email n'est envoyé par les
tests automatisés.

Validation locale du 18 décembre : TypeScript, compilation web, Ruff et mypy
passent, ainsi que les 12 tests de contact et le parcours navigateur contre
l'API réelle isolée. Le destinataire `mailto:` est vérifié sous l'article et
sur les pages Contact FR/HT/EN ; les captures ordinateur (1280 px) et mobile
(390 px) ont été inspectées, sans débordement ni erreur de page. Le plugin
Browser est absent de la session ; le scénario Playwright existant est utilisé.

Le lecteur retrouve « Notre engagement éditorial » après les sources de chaque
article, en français, créole ou anglais. « Contacter la rédaction » ouvre le
formulaire de la même langue avec la référence de l'article. La page contact
générale reste également utilisable sans connexion. Elle demande le nom, l'email,
l'objet et un message de 10 à 10 000 caractères, puis affiche une référence de
réception. Aucun délai de réponse n'est promis.

La référence d'article est résolue côté serveur depuis la version publique de
la langue concernée. Le titre, le slug et la révision publique sont conservés
au moment de l'envoi ; une correction ou un retrait ultérieur ne modifie pas
le message reçu. Un brouillon, une langue absente ou un identifiant inconnu ne
peut pas être utilisé pour créer une référence. Le formulaire reste disponible
en contact général si son lien d'article n'est plus valable.

La migration `0030_editorial_contact` crée `contact_messages` et `contact_events`.
Les coordonnées, le contenu et le contexte sont chiffrés avec
`AUTH_ENCRYPTION_KEY`. La clé existante doit être conservée et sauvegardée avec
les autres secrets d'exploitation pour permettre une restauration. Les limites
réutilisent les clés hachées du dispositif existant : cinq tentatives par adresse
réseau et trois par email sur une heure, y compris les nouvelles tentatives.
Un champ leurre complète la limitation. Le même `request_id` avec les mêmes
champs renvoie la même référence sans doubler le message ; sa réutilisation avec
d'autres champs est refusée.

Les droits `contact.read` et `contact.manage` sont accordés à l'Admin et au Super
Admin. Ils ouvrent **Rédaction → Messages à la rédaction**, puis choisissent
« À traiter », « Traités » ou « Tous les messages ». La fiche présente les
coordonnées fournies par l'expéditeur, le message et le contexte de l'article.
« Marquer comme traité » ou « Remettre à traiter » exige la version attendue et
conserve un événement avec l'acteur et la date. Une opération sans changement
ne crée pas de version. Ces actions ne transmettent aucun email ; une réponse
peut être préparée séparément à partir des coordonnées indiquées. Les lecteurs,
reporters, rédacteurs et traducteurs n'obtiennent pas ces accès par défaut.

Les routes sont `POST /api/v1/contact/messages` pour la réception publique et
`GET /api/v1/editorial/contacts`, `GET/PUT /api/v1/editorial/contacts/{id}` pour
la file privée. L'API publique renvoie seulement la référence de réception.
Les contenus ne sont jamais copiés dans les publications, les commentaires ni
le journal d'audit. Celui-ci expose le domaine `contact` avec l'action et les
identifiants, sans le texte ni l'email. Les gardes PostgreSQL empêchent la
réécriture des contenus et des événements. La migration refuse leur suppression
par un retour arrière : suivre `DEPLOIEMENT_VPS.md` pour les sauvegardes et la
restauration dans un environnement isolé.

Les tests `test_contact.py` couvrent réception HTTP, chiffrement, droits, conflit,
répétition, retrait d'article, limites et historique. Le test navigateur réel
utilise une API et un schéma PostgreSQL isolés, sans créer de message dans les
tables publiques du projet. Après la compilation de `web/`, il se lance ainsi :

```powershell
$env:SOUPLAS_TEST_DATABASE = "1"
$env:SOUPLAS_TEST_CONTACT_BROWSER = "1"
uv run pytest tests/test_contact_browser.py
Remove-Item Env:SOUPLAS_TEST_CONTACT_BROWSER
Remove-Item Env:SOUPLAS_TEST_DATABASE
```

Validation locale du contact : les 13 tests ciblés (dont le contrôle de la tête
Alembic) et le parcours navigateur contre l'API réelle passent. Ruff, mypy,
TypeScript, la compilation web et `alembic check` passent également. Les captures
du formulaire et de la file privée ont été inspectées sur ordinateur et mobile.
Les six scénarios web smoke, workspace, reader, editorial-history, operations et
newsletter passent sur la compilation finale. Le scénario workspace a été
relancé avec succès après une interruption de capture liée au manque d'espace
disque ; seul le cache de compilation généré a été supprimé. Le plugin Browser
n'est pas disponible dans cette session : Playwright et Edge sans interface ont
été utilisés, avec une véritable API pour le parcours de contact. Le résultat
de la suite Python générale et ses reprises figurent dans le bilan ci-dessous.

### Filtres publics

Les pages Articles, Actualités et Rubriques partagent le même formulaire et le
même nettoyage des paramètres. La route d'actualité impose son périmètre :
régional affiche le département haïtien, national n'affiche aucun filtre
géographique supplémentaire, international affiche continent et pays hors Haïti.
Dans Articles et Rubriques, le choix initial couvre tous les périmètres. Un
changement de périmètre efface les anciennes subdivisions ; un changement de
continent efface un pays devenu incompatible. Les libellés sont disponibles en
français, créole et anglais. Le formulaire est repliable sur mobile et le lien
de réinitialisation conserve la rubrique ou le périmètre imposé par la route.

Les anciennes URL sont redirigées vers leur forme nettoyée, en conservant les
filtres valides et la pagination. Une date impossible est retirée ; deux bornes
inversées sont retirées ensemble. La liste et la recherche HTTP refusent avec
422 les dates inversées, un pays inconnu, un pays hors du continent choisi ou
une subdivision incompatible avec le périmètre. Les appels historiques avec
`country_code=HT` pour un périmètre national ou régional restent acceptés.
Aucune migration ni modification des articles existants n'est nécessaire.

Les tests HTTP de `test_editorial_api.py` couvrent les deux endpoints ; le
scénario `web/tests/smoke.mjs` couvre le formulaire dépendant, les redirections,
la réinitialisation, les dates et le repli mobile. Le scénario Playwright du
dépôt est utilisé ; le plugin Browser n'est pas disponible dans cette session.

### Commandes de validation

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

Validation du lot multilingue (12 décembre 2026) : `ruff`, `mypy`, `alembic
upgrade head`, `alembic current`, `alembic check` et la suite `pytest` complète
passent avec PostgreSQL de test. Dans `web/`, `typecheck`, `build` et les scénarios
`test:smoke`, `test:workspace`, `test:reader`, `test:editorial-history`,
`test:operations` et `test:newsletter` passent. Les tests Python incluent les
appels HTTP, les droits par rôle, la publication indépendante et les médias par
langue. Aucun déploiement ni exercice de restauration des sauvegardes n'a été
effectué pendant cette validation locale.

Validation de la sélection de publication (16 décembre 2026) : Ruff, mypy,
`alembic check`, TypeScript et la compilation web passent. Les 14 contrôles
ciblés passent : dix tests de sélection et quatre reprises des contrats HTTP,
du parcours MVP et du reçu d'audience. Le test navigateur contre l'API réelle
passe également : sélection FR/EN, ajout HT ultérieur, dates conservées,
confirmation remise à zéro, droits d'accès et exception du Super Admin. Les
captures ont été inspectées ; les largeurs 320, 390, 768 et 1280 sont vérifiées.
Les six scénarios web smoke, workspace, reader, editorial-history, operations
et newsletter passent sur la compilation de ce lot. Le plugin Browser est
absent ; Playwright et Edge sans interface ont été utilisés.

La suite générale lancée sur l'état précédant ce dernier lot s'est achevée avec
491 tests réussis, un test navigateur optionnel ignoré et une erreur de connexion
PostgreSQL avant l'initialisation d'un test. Ce test a été relancé avec succès.
Une nouvelle exécution complète sur le lot de sélection s'est achevée en
45 min 46 s avec **498 tests réussis, 2 tests navigateur optionnels ignorés et
4 échecs**. Ces quatre scénarios HTTP utilisaient encore l'ancien contrat de
publication : classement public, trois périmètres géographiques, recherche et
publication de médias. Ils exigent désormais la confirmation et la révision
exacte d'approbation ; les quatre reprises ciblées passent. Les six tests de
l'outil de sauvegarde passent également : archives corrompues, chemins de
restauration, préservation des médias sources, environnement autorisé et
normalisation limitée des définitions PostgreSQL. La reprise groupée de ces
quatre scénarios et des six tests de sauvegarde sur `f97eb93` donne **10 tests
réussis en 33,89 s**. Les deux tests navigateur
optionnels (contact et sélection de publication) ont été exécutés séparément
avec succès contre une véritable API. Le code applicatif n'a pas changé
pendant cette validation ; seuls les quatre scénarios HTTP ont été adaptés et
l'outil de sauvegarde avec ses tests a été ajouté. La suite entière n'a pas
été relancée après ces ajustements de tests.

L'essai local de sauvegarde et de restauration de PostgreSQL et des médias a
réussi le 16 décembre 2026 : 55 tables, 1 325 lignes, 8 fichiers médias, schéma
et tête Alembic comparés. Aucun secret de configuration n'a été copié ; les
archives privées restent hors Git. La base temporaire a été nettoyée. Voir
`DEPLOIEMENT_VPS.md` pour la commande reproductible et les limites de cet essai.
Les vérifications des sauvegardes et des services de production restent à
réaliser lors de la livraison.

Avant une mise en production, suivre la sauvegarde PostgreSQL et médias, l'essai
de restauration, l'ordre de migration et les contrôles après déploiement de
[DEPLOIEMENT_VPS.md](DEPLOIEMENT_VPS.md). Les migrations `0026` et `0027`
refusent le retour arrière destructeur : une reprise nécessite la restauration
contrôlée de la base et des médias sauvegardés avant migration.
