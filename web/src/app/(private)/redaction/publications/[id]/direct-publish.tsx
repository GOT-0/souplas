import { workspaceAction } from '../../actions'

export function DirectPublish({ id, version, ready }: { id: string; version: number; ready: boolean }) {
  return <section className="workspace-panel"><h2>Publication directe exceptionnelle</h2>
    <p>Vous avez créé cet article. Le Super Admin peut confirmer sa propre validation. La soumission, l’approbation et la publication seront consignées séparément.</p>
    <form action={workspaceAction} className="stack-form">
      <input type="hidden" name="kind" value="publication-direct-publish" />
      <input type="hidden" name="id" value={id} />
      <input type="hidden" name="version" value={version} />
      <label>Motif de l’exception<textarea name="reason" required maxLength={2000} rows={2} /></label>
      <label><input type="checkbox" name="confirmation" value="yes" required /> Je confirme la validation et la mise en ligne de mon article.</label>
      <button className="primary-button" disabled={!ready}>Publier directement</button>
    </form>
  </section>
}
