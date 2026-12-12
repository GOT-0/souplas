import { workspaceAction } from '../../actions'

export function ReviewRejection({ id, version }: { id: string; version: number }) {
  return <section className="workspace-panel"><h2>Refuser l’article</h2>
    <form action={workspaceAction} className="stack-form">
      <input type="hidden" name="kind" value="publication-reject" />
      <input type="hidden" name="id" value={id} />
      <input type="hidden" name="version" value={version} />
      <label>Motif du refus<textarea name="reason" rows={3} required maxLength={2000} /></label>
      <button className="secondary-button">Refuser l’article</button>
    </form>
  </section>
}
