import { EditorSubmitButton } from '@/components/editor-submit-button'
import { workspaceAction } from '../../actions'
import type { Publication } from '@/lib/private-api'
import { taxonomyLabel } from '@/lib/taxonomy'

export function DirectPublish({ publication, ready }: { publication: Publication; ready: boolean }) {
  const { id, version } = publication
  const original = publication.translations?.find(item => item.language === publication.original_language)
  return <section className="workspace-panel"><h2>Publication directe exceptionnelle</h2>
    <p>Vous avez créé cet article. Le Super Admin peut confirmer sa propre validation. La soumission, l’approbation et la publication seront consignées séparément.</p>
    <div className="release-current"><h3>{original?.title ?? publication.title}</h3><p>{original?.excerpt}</p><p>Langue originale : {publication.original_language.toUpperCase()} · version de travail {version}</p><p>Signature : {publication.signature || 'Non renseignée'}</p><p>Classement : {[publication.geographic_scope, publication.category && taxonomyLabel('fr', publication.category), publication.department_code, publication.country_code, publication.locality].filter(Boolean).join(' · ') || 'Non renseigné'}</p><p>Cette exception met en ligne la langue originale. Les traductions conservent leur validation distincte.</p></div>
    <form action={workspaceAction} className="stack-form">
      <input type="hidden" name="kind" value="publication-direct-publish" />
      <input type="hidden" name="id" value={id} />
      <input type="hidden" name="version" value={version} />
      <label>Motif de l’exception<textarea name="reason" required maxLength={2000} rows={2} /></label>
      <label><input type="checkbox" name="confirmation" value="yes" required /> Je confirme la validation et la mise en ligne de mon article.</label>
      <EditorSubmitButton id={id} disabled={!ready} label="Publier directement" />
    </form>
  </section>
}
