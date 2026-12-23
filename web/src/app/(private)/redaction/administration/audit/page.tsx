import Link from 'next/link'
import { redirect } from 'next/navigation'
import { has, protectedApi, type AuditRecord } from '@/lib/private-api'
import { requireMe } from '@/lib/workspace'
import { Back, Empty, PageHead } from '../../workspace-ui'

type Query = Record<string, string | string[] | undefined>
const domains = ['identity', 'auth', 'reporting', 'editorial', 'media', 'community', 'newsletter', 'advertising', 'contact']
const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
function one(value: string | string[] | undefined): string { return typeof value === 'string' ? value : '' }
function validDate(value: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false
  const date = new Date(`${value}T12:00:00Z`)
  return !Number.isNaN(date.getTime()) && date.toISOString().slice(0, 10) === value
}

export default async function AuditPage({ searchParams }: { searchParams: Promise<Query> }) {
  const me = await requireMe()
  if (!has(me, 'audit.read')) redirect('/redaction/administration')
  const query = await searchParams
  const domain = domains.includes(one(query.domain)) ? one(query.domain) : ''
  const entityId = one(query.entity_id).trim()
  const actorId = one(query.actor_id).trim()
  const start = one(query.start)
  const end = one(query.end)
  const page = /^[1-9][0-9]{0,3}$/.test(one(query.page)) ? Number(one(query.page)) : 1
  const invalidDates = Boolean(start || end) && (!validDate(start) || !validDate(end) || end < start || (Date.parse(end) - Date.parse(start)) / 86400000 > 30)
  const invalidEntity = Boolean(entityId) && !uuid.test(entityId)
  const invalidActor = Boolean(actorId) && !uuid.test(actorId)
  const filters = new URLSearchParams()
  if (domain) filters.set('domain', domain)
  if (entityId && !invalidEntity) filters.set('entity_id', entityId)
  if (actorId && !invalidActor) filters.set('actor_id', actorId)
  if (start && end && !invalidDates) {
    filters.set('start', `${start}T00:00:00Z`)
    filters.set('end', `${end}T23:59:59.999Z`)
  }
  const apiQuery = new URLSearchParams(filters)
  apiQuery.set('limit', '20')
  apiQuery.set('offset', String((page - 1) * 20))
  const invalid = invalidDates || invalidEntity || invalidActor
  const events = invalid ? [] : await protectedApi<AuditRecord[]>(`/audit/events?${apiQuery}`)
  function pageLink(number: number): string {
    const params = new URLSearchParams()
    if (domain) params.set('domain', domain)
    if (entityId) params.set('entity_id', entityId)
    if (actorId) params.set('actor_id', actorId)
    if (start && end) { params.set('start', start); params.set('end', end) }
    if (number > 1) params.set('page', String(number))
    return `/redaction/administration/audit?${params}`
  }
  return <main><Back href="/redaction/administration">Administration</Back><PageHead section="Traçabilité" title="Journal d’audit" description="Événements classés du plus récent au plus ancien. La période par défaut couvre sept jours." />
    <form method="get" className="subscription-filters" aria-label="Filtrer le journal d’audit">
      <label>Domaine<select name="domain" defaultValue={domain}><option value="">Tous</option>{domains.map(item => <option key={item} value={item}>{item}</option>)}</select></label>
      <label>Du<input type="date" name="start" defaultValue={validDate(start) ? start : ''} /></label>
      <label>Au<input type="date" name="end" defaultValue={validDate(end) ? end : ''} /></label>
      <label>Identifiant de l’entité<input name="entity_id" defaultValue={entityId} placeholder="UUID facultatif" /></label>
      <label>Identifiant de l’acteur<input name="actor_id" defaultValue={actorId} placeholder="UUID facultatif" /></label>
      <button className="secondary-button">Filtrer</button><Link href="/redaction/administration/audit">Effacer</Link>
    </form>
    {invalidDates && <p className="form-notice form-notice--error" role="alert">Indiquez deux dates valides sur 31 jours calendaires maximum.</p>}
    {(invalidEntity || invalidActor) && <p className="form-notice form-notice--error" role="alert">Les identifiants doivent être des UUID valides.</p>}
    <section className="workspace-panel"><h2>Événements {page > 1 ? `· page ${page}` : ''}</h2>{events.length ? <div>{events.map(event => <div className="workspace-row audit-row" key={`${event.event_id}-${event.action}`}><span><strong>{event.action}</strong><small>{event.domain} · {event.entity_type}{event.version ? ` · version ${event.version}` : ''}</small><small>Entité : {event.entity_id || '—'} · acteur : {event.actor_id || 'système'}</small></span><time dateTime={event.occurred_at}>{new Intl.DateTimeFormat('fr', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(event.occurred_at))}</time></div>)}</div> : <Empty>Aucun événement pour cette sélection.</Empty>}
      {!invalid && <nav className="reader-pagination" aria-label="Pages du journal d’audit">{page > 1 ? <Link href={pageLink(page - 1)}>← Précédent</Link> : <span />}{events.length === 20 ? <Link href={pageLink(page + 1)}>Suivant →</Link> : null}</nav>}
    </section>
  </main>
}
