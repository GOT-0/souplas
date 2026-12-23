import type { Me, Publication } from '@/lib/private-api'
import { has } from '@/lib/private-api'
import { workspaceAction } from '../../actions'

export function EditorialSignature({ publication, me }: { publication: Publication; me: Me }) {
  const editable = has(me, 'publications.write') && ['draft', 'changes_requested'].includes(publication.status)
  return <section className="workspace-panel"><h2>Signature éditoriale</h2>
    <p>Rédacteur : {publication.editor_display_name ?? 'Non renseigné'}{publication.source_report_id ? ` · Reporter : ${publication.reporter_display_name ?? 'Non renseigné'}` : ''}</p>
    {editable ? <form action={workspaceAction} className="stack-form">
      <input type="hidden" name="kind" value="publication-signature" /><input type="hidden" name="id" value={publication.id} /><input type="hidden" name="version" value={publication.version} />
      <label>Signature publique<input name="signature" list="signature-suggestions" defaultValue={publication.signature ?? ''} required maxLength={200} /></label>
      <datalist id="signature-suggestions">{[...new Set([publication.editor_display_name, publication.reporter_display_name].filter((name): name is string => Boolean(name)))].map(name => <option key={name} value={name} />)}</datalist>
      <label>Motif du changement<textarea name="reason" required maxLength={2000} rows={2} /></label>
      <p>La signature est conservée avec la révision. Elle sera publique après validation et publication de la langue concernée.</p>
      <button className="secondary-button">Enregistrer la signature</button>
    </form> : <p>Signature publique : <strong>{publication.signature ?? 'Non renseignée dans cette version'}</strong></p>}
  </section>
}
