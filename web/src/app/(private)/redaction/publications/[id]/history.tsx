import Link from 'next/link'
import { protectedApi, type PublicationEvent, type PublicationRevision } from '@/lib/private-api'
import { Empty } from '../../workspace-ui'

type Query = Record<string, string | string[] | undefined>
function page(value: string | string[] | undefined): number {
  return typeof value === 'string' && /^[1-9][0-9]{0,3}$/.test(value) ? Number(value) : 1
}
function date(value: string): string {
  return new Intl.DateTimeFormat('fr', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value))
}

export async function PublicationHistory({ id, query }: { id: string; query: Query }) {
  const revisionPage = page(query.revisionPage)
  const eventPage = page(query.eventPage)
  const base = `/redaction/publications/${id}`
  const [revisions, events] = await Promise.all([
    protectedApi<PublicationRevision[]>(`/editorial/publications/${encodeURIComponent(id)}/revisions?limit=10&offset=${(revisionPage - 1) * 10}`, {}, base),
    protectedApi<PublicationEvent[]>(`/editorial/publications/${encodeURIComponent(id)}/events?limit=10&offset=${(eventPage - 1) * 10}`, {}, base),
  ])
  function link(revisionsAt: number, eventsAt: number): string {
    const params = new URLSearchParams()
    if (revisionsAt > 1) params.set('revisionPage', String(revisionsAt))
    if (eventsAt > 1) params.set('eventPage', String(eventsAt))
    return `${base}${params.size ? `?${params}` : ''}`
  }
  return <>
    <section className="workspace-panel"><h2>Révisions conservées</h2><p>Chaque version contient toutes les traductions et les médias associés à ce moment.</p>
      {revisions.length ? <div>{revisions.map(revision => <div className="workspace-row history-row" key={revision.version}><span><Link href={`${base}/revisions/${revision.version}`}><strong>Version {revision.version} ↗</strong></Link><small>{revision.snapshot.translations?.map(item => item.language.toUpperCase()).join(', ') || 'Aucune traduction'} · acteur {revision.actor_id}</small></span><time dateTime={revision.created_at}>{date(revision.created_at)}</time></div>)}</div> : <Empty>Aucune révision sur cette page.</Empty>}
      <nav className="reader-pagination" aria-label="Pages des révisions">{revisionPage > 1 ? <Link href={link(revisionPage - 1, eventPage)}>← Précédent</Link> : <span />}{revisions.length === 10 ? <Link href={link(revisionPage + 1, eventPage)}>Suivant →</Link> : null}</nav>
    </section>
    <section className="workspace-panel"><h2>Journal éditorial</h2>
      {events.length ? <div>{events.map(event => <div className="workspace-row history-row" key={`${event.version}-${event.action}`}><span><strong>{event.action}</strong><small>Version {event.version} · acteur {event.actor_id}</small></span><time dateTime={event.occurred_at}>{date(event.occurred_at)}</time></div>)}</div> : <Empty>Aucun événement sur cette page.</Empty>}
      <nav className="reader-pagination" aria-label="Pages du journal éditorial">{eventPage > 1 ? <Link href={link(revisionPage, eventPage - 1)}>← Précédent</Link> : <span />}{events.length === 10 ? <Link href={link(revisionPage, eventPage + 1)}>Suivant →</Link> : null}</nav>
    </section>
  </>
}
