# Medias : bibliotheque d'images et publications

La migration `0007_media` ajoute `media_assets`, `media_events`, `editorial_media`
et `editorial_live_media`. Le MVP gere les images JPEG, PNG et WebP fixes.

## Import et stockage

Les reporters, editeurs et administrateurs peuvent importer une image avec
`POST /api/v1/media`, en multipart : `file`, `title`, `credit` et `license`.
Le titre, le credit et l'autorisation ou licence sont obligatoires. La session
et la MFA des roles internes sont verifiees avant le traitement de l'image.

Le fichier est identifie par son contenu, decode puis reencode. Le nom et le
type MIME declares par le client ne determinent ni le chemin ni le format stocke.
L'orientation est appliquee et les metadonnees EXIF, GPS, XMP, profils et
commentaires ne sont pas conserves dans le fichier normalise. Le traitement
utilise [Pillow](https://pillow.readthedocs.io/en/stable/handbook/security.html).
Les SVG, fichiers animes, fichiers illisibles et autres formats sont refuses (`422`).

Configuration possible dans `.env`, avec ces valeurs par defaut :

```dotenv
MEDIA_STORAGE_PATH=var/media
MEDIA_MAX_BYTES=10485760
MEDIA_MAX_PIXELS=20000000
```

La limite de 10 Mio s'applique au fichier entrant et au fichier reencode ; la
limite de pixels s'applique avant le decodage complet. Le corps HTTP complet
est egalement limite, avec une marge de 64 Kio pour le multipart. Un depassement
renvoie `413`, y compris sans en-tete Content-Length.

Les fichiers sont stockes sous un nom genere a partir d'un UUID. Le dossier
n'est pas expose par un serveur de fichiers statiques. Dans Compose, `./var/media`
est monte dans le conteneur API pour conserver les fichiers apres recreation.
Les sauvegardes doivent conserver ensemble PostgreSQL et ce dossier.

Un echec de transaction apres l'ecriture annule l'import et retire uniquement
le nouveau fichier. Un arret brutal entre l'ecriture du fichier et le commit
peut laisser un fichier orphelin : aucune collecte automatique n'est ajoutee
dans cette etape. Les fichiers references et les fichiers archives sont conserves.

## Acces et historique

| Permission | Reporter | Editeur | Administrateur |
|---|---|---|---|
| `media.upload` | Oui | Oui | Oui |
| `media.read_own` | Oui | Oui | Oui |
| `media.read_all` | Non | Oui | Oui |
| `media.archive` | Non | Non | Oui |

Un reporter ne consulte que ses imports. L'equipe editoriale consulte la
bibliotheque complete. Un media d'un autre reporter renvoie `404` lorsque
l'appelant n'a pas `media.read_all`. Les privileges restent explicites.

| Methode | Route | Acces |
|---|---|---|
| GET / POST | `/api/v1/media` | Liste / import autorises |
| GET | `/api/v1/media/{id}` | Metadonnees privees |
| GET | `/api/v1/media/{id}/preview` | Fichier normalise, session requise |
| POST | `/api/v1/media/{id}/archive` | Administrateur, version et motif requis |
| GET | `/api/v1/media/{id}/content` | Public, uniquement si une publication en ligne l'utilise |

La liste accepte `include_archived`, `limit` (1 a 100) et `offset`.
Les chemins internes et les noms d'origine ne sont pas exposes. Les reponses
d'images portent le type verifie, `nosniff`, `Content-Disposition: inline` et
`Cache-Control: no-store`.

Le fichier, ses dimensions, son empreinte SHA-256, ses credits et sa licence sont
immuables. Pour corriger un credit, importer un nouveau media puis remplacer
l'association dans un brouillon. Le journal des imports et archivages est
protege contre modification ou suppression dans PostgreSQL.

Archiver exige `expected_version` et `reason`. Le media ne doit etre utilise
ni dans un contenu courant ni dans une version en ligne. Une version depassee
ou une reference existante renvoie `409`. Les fichiers archives restent
consultables en prive pour l'historique et ne peuvent plus etre rattaches.

## Association aux articles

Ces routes exigent `publications.write` et un droit de consultation du media :

- `POST /api/v1/editorial/publications/{id}/media` : ajouter une image ;
- `PUT /api/v1/editorial/publications/{id}/media/{language}/{media_id}` : modifier
  sa position, son texte alternatif, sa legende ou son usage en couverture ;
- `DELETE /api/v1/editorial/publications/{id}/media/{language}/{media_id}` :
  retirer l'association, avec `expected_version` et `reason` dans le corps JSON.

Exemple de corps pour l'ajout :

```json
{
  "expected_version": 1,
  "media_id": "UUID_DU_MEDIA",
  "language": "fr",
  "position": 0,
  "is_cover": true,
  "alt_text": "Habitants autour du point d'eau",
  "caption": "Photographie de terrain dans la commune."
}
```

La traduction visee doit exister. Chaque langue accepte jusqu'a 20 images,
aux positions 0 a 19, avec une seule couverture. Une position ou une couverture
deja occupee renvoie `409`. Le texte alternatif est obligatoire ; la legende
est optionnelle. Les positions peuvent comporter des espaces.

Les associations ne changent qu'en `draft` ou `changes_requested`, avec controle
de version. Chaque ajout, modification ou retrait cree une revision complete
et un evenement d'audit. Le contributeur ne peut pas approuver ses changements.
La restauration remet aussi les associations et legendes de l'ancienne revision.
Une ancienne revision sans medias est compatible ; une revision contenant un
media archive ne peut pas etre restauree et l'operation est annulee.

L'approbation et la mise en ligne copient uniquement les associations approuvees.
L'article public expose `media` avec les credits, la licence, les dimensions,
les legendes et des URL relatives vers le contenu. Les images non publiees
renvoient `404` sans session. Les changements apportes au brouillon conservent
les images et legendes precedemment publiees jusqu'a une nouvelle publication.
Les triggers PostgreSQL verifient la correspondance avec la revision approuvee.

Le retrait de l'article retire ses associations publiques. Une image partagee
reste accessible tant qu'un autre article en ligne l'utilise. Detacher l'image
d'un brouillon ne retire pas l'image de l'ancienne version en ligne.

## Verification

```powershell
uv run alembic current
uv run alembic check
uv run ruff check .
uv run mypy src
$env:SOUPLAS_TEST_DATABASE = "1"
uv run pytest
Remove-Item Env:SOUPLAS_TEST_DATABASE
docker compose exec db psql -U souplas -d souplas -c '\dt *media*'
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health/ready
```

Les tests importent les images dans un dossier temporaire et executent les
migrations dans des schemas temporaires annules en fin de test. Aucun compte,
article ou media de demonstration n'est cree dans les tables du projet.

Depuis `0010_operations`, une image peut aussi etre rendue publique par une
annonce active dans son calendrier. Une campagne non archivee protege son
image contre l'archivage, meme au brouillon. Voir [OPERATIONS.md](OPERATIONS.md).
