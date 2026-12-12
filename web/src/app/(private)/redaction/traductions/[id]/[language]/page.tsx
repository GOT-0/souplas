import { notFound, redirect } from 'next/navigation'
import { ApiError, has, protectedApi, type AssignedTranslation } from '@/lib/private-api'
import { requireMe } from '@/lib/workspace'
import { workspaceAction } from '../../../actions'
import { Back, Notice, PageHead } from '../../../workspace-ui'

export default async function AssignedTranslationPage({ params, searchParams }: {
  params: Promise<{ id: string; language: string }>
  searchParams: Promise<Record<string, string | string[] | undefined>>
}) {
  const { id, language } = await params
  if (!['fr', 'ht', 'en'].includes(language)) notFound()
  const target = `/redaction/traductions/${id}/${language}` as const
  const me = await requireMe(target)
  if (!has(me, 'translations.read_assigned')) redirect('/redaction')
  let item: AssignedTranslation
  try { item = await protectedApi<AssignedTranslation>(`/editorial/assigned-translations/${encodeURIComponent(id)}/${language}`, {}, target) }
  catch (error) { if (error instanceof ApiError && [403, 404].includes(error.status)) notFound(); throw error }
  const editable = has(me, 'translations.write_assigned') && ['draft', 'changes_requested', 'published'].includes(item.workflow.status)
  return <main>
    <Back href="/redaction/traductions">Traductions attribuées</Back>
    <PageHead section={`Traduction / ${language.toUpperCase()}`} title={item.translation.title} description={`État : ${item.workflow.status} · article v${item.version} · source approuvée v${item.workflow.source_version}`} />
    <Notice searchParams={searchParams} />
    {item.workflow.due_at && <p className="status-pill">Échéance : {new Intl.DateTimeFormat('fr', { dateStyle: 'long', timeZone: 'America/Port-au-Prince' }).format(new Date(item.workflow.due_at))}</p>}
    {item.workflow.instructions && <section className="workspace-panel"><h2>Consignes</h2><p className="long-text">{item.workflow.instructions}</p></section>}
    <section className="workspace-panel"><h2>Original de référence · {item.reference.language.toUpperCase()}</h2><h3>{item.reference.title}</h3><p>{item.reference.excerpt}</p><p className="long-text">{item.reference.body}</p></section>
    <section className="workspace-panel"><h2>Traduction · {language.toUpperCase()}</h2>
      {editable ? <form action={workspaceAction} className="stack-form">
        <input type="hidden" name="kind" value="translation-assigned-save" /><input type="hidden" name="id" value={id} /><input type="hidden" name="language" value={language} /><input type="hidden" name="version" value={item.version} />
        <label>Slug<input name="slug" defaultValue={item.translation.slug} pattern="[a-z0-9]+(-[a-z0-9]+)*" required readOnly={Boolean(item.workflow.first_published_at)} /></label>
        <label>Titre<input name="title" defaultValue={item.translation.title} required /></label>
        <label>Résumé<textarea name="excerpt" defaultValue={item.translation.excerpt} maxLength={2000} rows={3} /></label>
        <label>Article<textarea name="body" defaultValue={item.translation.body} maxLength={100000} rows={16} /></label>
        <label>Motif de la révision <small>(facultatif)</small><input name="reason" /></label>
        <button className="primary-button">Enregistrer la traduction</button>
      </form> : <p className="long-text">{item.translation.body}</p>}
    </section>
    {editable && has(me, 'translations.submit_assigned') && <section className="workspace-panel"><h2>Soumettre la traduction</h2><p>Enregistrez vos dernières modifications avant la soumission.</p><form action={workspaceAction}><input type="hidden" name="kind" value="translation-assigned-submit" /><input type="hidden" name="id" value={id} /><input type="hidden" name="language" value={language} /><input type="hidden" name="version" value={item.version} /><button className="secondary-button" disabled={!item.translation.excerpt.trim() || !item.translation.body.trim()}>Soumettre à la relecture →</button></form></section>}
    {item.workflow.status === 'submitted' && <p className="status-pill">En attente d’une validation indépendante</p>}
  </main>
}
