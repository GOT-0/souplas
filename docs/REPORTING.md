# Reporters et rapports

Ce module prepare les materiaux de reportage. Un rapport accepte peut servir
au travail editorial suivant ; il ne constitue pas une publication. Les
publications, traductions, medias et validations editoriales seront developpes ensuite.

## Comptes et permissions

Un reporter est un utilisateur auquel l'administrateur attribue le role `reporter`
via `/api/v1/identity`. Un editeur utilise le role `editor`. La migration ne cree
aucun compte. Les trois roles internes accedent au module avec une session valide
et les permissions attribuees.

| Permission | Reporter | Editeur | Administrateur |
|---|---|---|---|
| `reporting.propose` | Oui | Non | Oui |
| `reporting.read_own` | Oui | Non | Oui |
| `reporting.write_own` | Oui | Non | Oui |
| `reporting.read_all` | Non | Oui | Oui |
| `reporting.manage` | Non | Oui | Oui |
| `reporting.review` | Non | Oui | Oui |

Les lecteurs n'ont aucun acces. Les roles ne s'heritent pas par priorite.

- Le reporter consulte ses propositions et celles actuellement affectees a son
  compte. Il consulte et modifie les rapports de ses affectations actives.
- Les editeurs et administrateurs consultent tous les sujets, rapports et sources.
  Ecrire exige toutefois une affectation personnelle et `reporting.write_own`,
  meme pour un administrateur.
- Decider de son propre sujet ou examiner son propre rapport est refuse, y compris
  aux administrateurs. Un autre editeur ou administrateur doit intervenir, sauf si
  le compte possede `super_admin.manage` : la decision personnelle est alors auditee.
- Le createur initial ne peut pas examiner son rapport apres une reaffectation.
- Une reaffectation retire l'acces au rapport a l'ancien reporter. L'auteur de la
  proposition conserve l'acces a cette proposition et a son journal.
- Le compte, la session et les droits sont recontroles a chaque operation.
  L'identite de l'auteur provient de la session validee.

## Parcours

1. Le reporter cree un sujet `draft` : titre, resume, lieu optionnel.
2. Il le soumet (`submitted`) ; le contenu n'est plus modifiable pendant la decision.
3. L'editeur l'accepte (`accepted`) et choisit un compte actif disposant de
   `reporting.write_own`.
   La decision et l'affectation sont atomiques.
   L'echeance optionnelle doit etre future.
4. Un rejet (`rejected`) exige un motif. L'auteur peut modifier le sujet, ce qui
   le remet en brouillon, puis le soumettre a nouveau.
5. Le reporter affecte cree l'unique rapport du sujet accepte : titre, texte,
   langue `fr`, `ht` ou `en`, et sources optionnelles au stade brouillon.
6. Il enregistre ses modifications, puis soumet (`submitted`). Une source au
   minimum est obligatoire. Un rapport soumis est non modifiable.
7. L'editeur accepte (`accepted`) ou demande des corrections (`changes_requested`)
   avec un motif. Le reporter peut corriger et soumettre a nouveau.

Un rapport accepte est fige. Reaffecter est autorise avant sa creation ou pendant
`draft` / `changes_requested`, et refuse pendant `submitted` / `accepted`.
L'ancienne affectation est revoquee et conservee. Une seule affectation active
est autorisee par sujet.

## Routes HTTP

Prefixe : `/api/v1/reporting`. Toutes les routes exigent
`Authorization: Bearer <jeton de session>`. Swagger : <http://127.0.0.1:8000/docs>.

| Methode | Route | Operation |
|---|---|---|
| GET | `/reporters` | Comptes eligibles, pour les responsables d'affectation |
| GET / POST | `/proposals` | Lister / creer les sujets |
| GET / PUT | `/proposals/{id}` | Consulter / modifier |
| POST | `/proposals/{id}/submit` | Soumettre |
| POST | `/proposals/{id}/decision` | Accepter et affecter, ou rejeter |
| GET / POST | `/proposals/{id}/assignments` | Historique / reaffectation |
| GET | `/proposals/{id}/events` | Journal du sujet et du rapport |
| GET / POST | `/reports` | Lister / creer les rapports |
| GET / PUT | `/reports/{id}` | Consulter / modifier le contenu et les sources |
| POST | `/reports/{id}/submit` | Soumettre le rapport |
| POST | `/reports/{id}/review` | Accepter ou demander des corrections |
| GET | `/reports/{id}/revisions` | Versions conservees |

Les listes de sujets et de rapports acceptent `status`, `limit` (1 a 100,
20 par defaut), `offset` (0 par defaut). L'annuaire, le journal et les revisions
acceptent `limit` et `offset`. L'annuaire fournit seulement `user_id` et
`display_name`, sans email ni information MFA. L'historique des affectations
renvoie toutes les affectations du sujet.

Modifier un objet existant exige `expected_version`, obtenu lors de sa consultation.
Une version depassee renvoie `409` : relire l'objet avant de retenter. Un sujet ou
rapport appartenant a un autre reporter renvoie `404`. Une permission manquante
renvoie `403`, une session invalide `401`, une entree ou decision incomplete `422`.

Exemples de corps JSON, en remplacant les identifiants par les UUID de l'API :

```json
{"title": "Acces a l'eau", "summary": "Enquete locale", "location": "Port-au-Prince"}
```

```json
{"expected_version": 1}
```

```json
{"expected_version": 2, "decision": "accept", "reporter_id": "UUID_DU_REPORTER"}
```

```json
{
  "proposal_id": "UUID_DU_SUJET",
  "title": "Observations sur place",
  "body": "Texte du rapport...",
  "language": "fr",
  "sources": [{"label": "Entretien sur place", "notes": "Elements recueillis"}]
}
```

```json
{"expected_version": 2, "decision": "request_changes", "reason": "Preciser les dates"}
```

Un `PUT` remplace tous les champs de contenu et la liste des sources : renvoyer
les sources a conserver. Une source contient un libelle, une URL HTTP/HTTPS
optionnelle et des notes optionnelles. Le serveur ne visite aucune URL. Aucune
route publique ne diffuse ces contenus. Les reponses portent `Cache-Control: no-store`.

## Base et conservation

La migration `0004_reporters_reports` ajoute : `reporting_proposals`,
`reporting_assignments`, `reporting_reports`, `reporting_sources`,
`reporting_revisions`, `reporting_events`.

Chaque creation, modification ou changement de statut de rapport conserve un
instantane complet avec ses sources, son auteur et sa date. Le journal conserve
les acteurs, operations et motifs de decision. Des triggers PostgreSQL interdisent
la modification et la suppression des revisions et du journal. Aucune route de
suppression n'est exposee ; le downgrade refuse de retirer des tables remplies.

Statuts, langues, versions positives, unicites et liens sont controles en base.
Les changements de statut, sources, instantanes et audit sont transactionnels.
L'ordre des verrous est comptes, proposition, rapport. La migration preserve
les permissions et les attributions de roles existantes.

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
docker compose exec db psql -U souplas -d souplas -c '\dt reporting_*'
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health/ready
```

Les tests de domaine et HTTP appliquent les migrations reelles dans un schema
temporaire propre a chaque test. Une transaction annule le schema et ses donnees
apres chaque test. Aucun compte de demonstration n'est ajoute a la base.
