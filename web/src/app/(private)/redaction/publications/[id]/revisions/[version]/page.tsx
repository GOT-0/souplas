import { RichText } from '@/components/rich-text'
import { notFound } from 'next/navigation'
import { ApiError, has, protectedApi, type Publication, type PublicationRevision, type Translation } from '@/lib/private-api'
import { requireMe } from '@/lib/workspace'
import { workspaceAction } from '../../../../actions'
import { Back, PageHead } from '../../../../workspace-ui'

function comparison(before: Translation | undefined, current: Translation | undefined): string {
  if (!before) return 'Ajoutée depuis cette révision'
  if (!current) return 'Absente de la version courante'
  return before.slug === current.slug && before.title === current.title && before.excerpt === current.excerpt && before.body === current.body && before.public_references === current.public_references && JSON.stringify(before.body_document ?? null) === JSON.stringify(current.body_document ?? null) && JSON.stringify(before.references_document ?? null) === JSON.stringify(current.references_document ?? null) ? 'Identique' : 'Modifiée'
}

export default async function RevisionPage({ params }: { params: Promise<{ id: string; version: string }> }) {
  const { id, version } = await params
  const returnTo = `/redaction/publications/${id}/revisions/${version}` as const
  const me = await requireMe(returnTo)
  if (!has(me, 'publications.read') || !/^[1-9][0-9]*$/.test(version)) notFound()
  const base = `/editorial/publications/${encodeURIComponent(id)}`
  let publication: Publication
  let revision: PublicationRevision
  try {
    ;[publication, revision] = await Promise.all([
      protectedApi<Publication>(base, {}, returnTo),
      protectedApi<PublicationRevision>(`${base}/revisions/${version}`, {}, returnTo),
    ])
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) notFound()
    throw error
  }
  const snapshot = revision.snapshot
  const languages = [...new Set([...(snapshot.translations || []).map(item => item.language), ...(publication.translations || []).map(item => item.language)])]
  const canRestore = has(me, 'publications.restore') && has(me, 'publications.write') && ['draft', 'changes_requested'].includes(publication.status) && revision.version !== publication.version
  return <main>
    <Back href={`/redaction/publications/${id}`}>Publication courante</Back>
    <PageHead section="Historique éditorial" title={`Révision ${revision.version}`} description={`Instantané du ${new Intl.DateTimeFormat('fr', { dateStyle: 'long', timeStyle: 'short' }).format(new Date(revision.created_at))} · acteur ${revision.actor_id}`} />
    <section className="workspace-panel"><h2>Comparaison avec la version {publication.version}</h2><div className="statistics-table-wrap"><table className="statistics-table"><thead><tr><th scope="col">Langue</th><th scope="col">État du contenu</th><th scope="col">Slug de cette révision</th></tr></thead><tbody>{languages.map(language => { const old = snapshot.translations?.find(item => item.language === language); const current = publication.translations?.find(item => item.language === language); return <tr key={language}><td>{language.toUpperCase()}</td><td>{comparison(old, current)}</td><td>{old?.slug || '—'}</td></tr> })}</tbody></table></div><p className="fine-print">Médias : {snapshot.media?.length || 0} dans cette révision, {publication.media?.length || 0} dans la version courante.</p></section>
    <p>Signature : {snapshot.signature ?? "Non renseignée"} (actuelle : {publication.signature ?? "Non renseignée"})</p>
    <section className="workspace-panel"><h2>Contenu conservé</h2>{snapshot.translations?.map(item => <div className="translation-block" key={item.language}><div className="translation-head"><span className="status-pill">{item.language.toUpperCase()}</span><strong>{item.title}</strong></div><p><strong>Slug :</strong> {item.slug}</p><p><strong>Résumé :</strong> {item.excerpt}</p><RichText document={item.body_document} text={item.body} media={snapshot.media} mediaBase="/api/v1/media/preview" /><h3>Sources et crédits</h3><RichText document={item.references_document} text={item.public_references} /></div>)}</section>
    <section className="workspace-panel"><h2>Médias conservés</h2>{snapshot.media?.length ? snapshot.media.map((item, index) => <p key={`${item.media_id}-${index}`}><strong>{item.language.toUpperCase()}</strong> · {item.alt_text}{item.is_cover ? ' · couverture' : ''}{item.caption ? ` · ${item.caption}` : ''}</p>) : <p>Aucun média dans cette révision.</p>}</section>
    {canRestore && <section className="workspace-panel"><h2>Restaurer cette révision</h2><p>Cette action remplacera toutes les traductions et associations de médias courantes. Elle créera une nouvelle version et conservera l’historique.</p><form action={workspaceAction} className="stack-form"><input type="hidden" name="kind" value="publication-restore" /><input type="hidden" name="id" value={id} /><input type="hidden" name="version" value={publication.version} /><input type="hidden" name="revision_version" value={revision.version} /><label>Motif de la restauration<textarea name="reason" rows={3} maxLength={2000} required /></label><button className="secondary-button">Restaurer la révision {revision.version}</button></form></section>}
  </main>
}
