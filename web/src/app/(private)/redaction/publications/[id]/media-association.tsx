import Link from 'next/link'

import type { Media, Publication } from '@/lib/private-api'
import { workspaceAction } from '../../actions'

export function MediaAssociation({ publication, media, canWrite, canUpload }: {
  publication: Publication
  media: Media[]
  canWrite: boolean
  canUpload: boolean
}) {
  if (!canWrite) return null

  const editable = publication.status === 'draft' || publication.status === 'changes_requested'
  const activeMedia = media.filter(item => item.status === 'active')

  return <section className="workspace-panel" aria-labelledby="media-association-title">
    <h2 id="media-association-title">Associer une image</h2>
    {!editable ? <p>Pour ajouter une image, l’article doit être en brouillon ou en corrections. Si la version est déjà publiée, utilisez « Rouvrir pour correction », puis soumettez, approuvez et publiez la nouvelle version.</p>
      : activeMedia.length === 0 ? <p role="status">Aucune image active n’est disponible dans la bibliothèque. Téléversez d’abord une image, puis revenez sur cette publication.</p>
        : <form action={workspaceAction} className="stack-form">
          <input type="hidden" name="kind" value="media-attach" />
          <input type="hidden" name="id" value={publication.id} />
          <input type="hidden" name="version" value={publication.version} />
          <label>Média<select name="media_id" required><option value="">Choisir</option>{activeMedia.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}</select></label>
          <label>Langue<select name="language">{publication.languages.map(language => <option key={language} value={language}>{language.toUpperCase()}</option>)}</select></label>
          <label>Position<input name="position" type="number" min="0" max="19" defaultValue="0" required /></label>
          <label>Texte alternatif<input name="alt_text" maxLength={1000} required /></label>
          <label>Légende<input name="caption" maxLength={2000} /></label>
          <label className="checkbox-label"><input name="is_cover" type="checkbox" /> Image de couverture</label>
          <button className="secondary-button">Associer le média</button>
        </form>}
    {canUpload ? <p className="fine-print"><Link href="/redaction/medias">Téléverser ou gérer les images ↗</Link></p> : null}
  </section>
}
