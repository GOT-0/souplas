# Commentaires et moderation

L'etape 7 du MVP ajoute `0008_community` et quatre tables :
`community_comments`, `community_comment_events`, `community_reports` et
`community_report_events`. Les routes se trouvent sous `/api/v1/community`.
L'interface web affiche les commentaires et reponses approuves, permet leur
creation et leur signalement par les comptes autorises, et permet la moderation.
`/compte/commentaires` affiche les etats des commentaires et signalements du
compte, permet la modification et le retrait des commentaires. Les actions
passent par les permissions et controles de version de l'API.

## Publication et discussion

Un compte actif avec la permission `comments.create` peut
commenter une traduction fr/ht/en actuellement en ligne. Le commentaire conserve
la reference de la revision approuvee de l'article au moment de son envoi.
Un brouillon ou une langue non publiee n'accepte aucun commentaire.

Chaque commentaire commence en `pending`, meme s'il provient d'un administrateur.
Un editeur ou administrateur different de son auteur peut l'approuver.
La moderation exige toujours une permission explicite et une session valide.

| Action | Etats de depart | Etat obtenu |
|---|---|---|
| Approuver | pending, rejected, hidden | approved |
| Refuser avec motif | pending | rejected |
| Masquer avec motif | approved | hidden |
| Modifier son texte | Tous sauf deleted | pending |
| Retirer son commentaire | Tous sauf deleted | deleted |

Toute modification du texte exige une nouvelle validation. Elle retire
immediatement le commentaire de l'API publique et remet a zero les informations
de moderation courantes. L'historique conserve le texte et la decision precedents.
Le retrait est logique et irreversible ; les anciens textes restent dans l'audit
prive. L'auteur peut encore retirer son commentaire apres le retrait de l'article.

Une reponse exige `parent_id` et `parent_version`, sur un commentaire racine
approuve de la meme publication et de la meme langue. Un seul niveau de reponses
est autorise. Une reponse passe elle aussi par la moderation. Si le parent est
masque, modifie, retire ou si son auteur devient inactif, ses reponses disparaissent
de l'API publique. Les reponses deja approuvees redeviennent visibles lorsque le
parent redevient visible. Leur historique reste conserve.

Le retrait editorial masque toute la discussion. La reouverture d'un article
pour correction conserve la discussion de sa derniere version en ligne.
Un compte inactif, supprime logiquement, ou sans verification email ni activation
administrateur n'a pas de commentaires visibles ; ses commentaires en attente
ne peuvent pas etre approuves.

Les DTO publics contiennent uniquement l'identifiant du commentaire, son parent,
sa langue, le nom d'affichage conserve lors de l'envoi, le texte, sa version et
ses dates. Les identifiants de comptes, emails, motifs de moderation, revisions
sources et signalements restent prives. Les reponses HTTP utilisent `no-store`.
Le texte est du texte brut : le futur client doit l'afficher avec echappement,
sans insertion HTML directe.

## Signalements

Un compte autorise peut signaler un commentaire actuellement visible, appartenant
a quelqu'un d'autre. Il fournit sa version courante, une categorie
(`spam`, `abuse`, `hate`, `off_topic`, `other`) et un motif.
Un utilisateur ne peut signaler qu'une fois une revision precise du commentaire,
meme apres cloture. Une nouvelle revision approuvee peut etre signalee a nouveau.

Le signalement conserve la revision exacte et une copie du commentaire dans son
evenement initial. Son auteur voit ses propres signalements. Les editeurs et
administrateurs ont acces a la file complete et a l'audit, avec les permissions
`comments.read_all` et `comments.moderate`.

Un moderateur ne peut traiter ni son propre signalement ni un signalement sur
son propre commentaire. Avec un motif obligatoire, il peut resoudre (`resolved`)
ou classer (`dismissed`) un signalement ouvert. La cloture est definitive.
La resolution peut aussi masquer le commentaire dans la meme transaction :
`hide_comment=true` et `comment_expected_version` sont alors obligatoires.
Cette action exige que la version courante soit toujours celle signalee.
Un ancien signalement ne peut donc pas masquer un texte corrige depuis.
Une erreur annule le masquage, la resolution et leurs deux traces d'audit.

## Permissions et limites

La migration attribue explicitement aux roles reader, reporter, editor et admin :
`comments.create`, `comments.read_own`, `comments.update_own`,
`comments.delete_own`, `comments.report`. Seuls editor et admin recoivent
`comments.read_all` et `comments.moderate`. Les droits et l'etat du compte et
de sa session sont controles a chaque operation.

Dans `.env`, `COMMENTS_WRITE_LIMIT` vaut 10 par defaut et
`COMMENTS_LIMIT_SECONDS` vaut 300. La limite est appliquee separement par compte
pour la creation, la modification et les signalements, aux operations reussies.
Une saturation renvoie HTTP 429 avec `Retry-After`. Le retrait et la moderation
restent possibles lorsque cette limite est atteinte.

Les ecritures verrouillent le compte, la publication, le commentaire puis le
signalement. Chaque mutation exige `expected_version` et incremente la version.
PostgreSQL protege les references sources, les textes apres retrait et les
evenements contre la reecriture ou la suppression. Les cles etrangeres et les
index couvrent les versions sources, les parents, les auteurs et les files.
Le downgrade est refuse si des commentaires ou signalements existent.

## Routes

Prefixe commun : `/api/v1/community`. Pagination : `limit` de 1 a 100,
`offset` positif ou nul.

| Methode | Chemin | Acces |
|---|---|---|
| GET | /publications/{id}/comments | Public, language=fr par defaut ; parent_id pour les reponses |
| POST | /publications/{id}/comments | Compte autorise, language et body |
| GET | /comments/{id} | Commentaire visible uniquement |
| GET | /comments/me | Ses commentaires, filtre status facultatif |
| GET | /comments/me/{id} | Son commentaire, y compris prive |
| PUT | /comments/{id} | Auteur, expected_version et body |
| DELETE | /comments/{id} | Auteur, expected_version et reason facultatif dans le corps JSON |
| POST | /comments/{id}/reports | Compte autorise, expected_version, category et reason |
| GET | /reports/me | Ses signalements, filtre status facultatif |
| GET | /moderation/comments | File, status=pending ; filtres publication_id et language |
| POST | /moderation/comments/{id} | expected_version, decision et reason selon la decision |
| GET | /moderation/comments/{id}/events | Audit prive pagine par version |
| GET | /moderation/reports | File, status=open |
| POST | /moderation/reports/{id}/resolve | Decision, motif, version et masquage facultatif |
| GET | /moderation/reports/{id}/events | Audit prive pagine par version |

## Verification locale

```powershell
uv run alembic current
uv run alembic check
docker compose exec db psql -U souplas -d souplas -c "\dt community_*"
uv run ruff check .
uv run mypy src
$env:SOUPLAS_TEST_DATABASE = "1"
uv run pytest
Remove-Item Env:SOUPLAS_TEST_DATABASE
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health/ready
```

Les tests PostgreSQL utilisent les migrations reelles dans des schemas
transactionnels isoles, annules apres chaque test. Ils ne creent aucun compte
ou commentaire persistant dans les tables de production locale et n'envoient
aucun email reel.

Verification manuelle de l'interface : sur un article publie, se connecter
avec un compte lecteur actif, publier un commentaire et verifier qu'il apparait
en attente dans `/compte/commentaires`. Le faire approuver par un autre compte
autorise a moderer, puis verifier sa presence publique. Repondre au commentaire,
signaler un commentaire d'un autre auteur, modifier son propre texte puis le
retirer. Chaque nouveau texte attend une nouvelle moderation ; un retrait ne
reparait pas publiquement.
