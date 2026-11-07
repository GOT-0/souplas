import { redirect } from 'next/navigation'
import { has, protectedApi, type AuditRecord } from '@/lib/private-api'
import { requireMe } from '@/lib/workspace'
import { Back, Empty, PageHead } from '../../workspace-ui'

export default async function AuditPage() {
  const me = await requireMe()
  if (!has(me, 'audit.read')) redirect('/redaction/administration')
  const events = await protectedApi<AuditRecord[]>('/audit/events?limit=100')
  return <main><Back href="/redaction/administration">Administration</Back><PageHead section="Traçabilité" title="Journal d’audit" description="Jusqu’à 100 événements des sept derniers jours, conservés par l’API." />
    <section className="workspace-panel"><h2>Événements récents</h2>{events.length ? <div>{events.map(event => <div className="workspace-row" key={event.event_id}><span><strong>{event.action}</strong><small>{event.domain} · {event.entity_type}{event.entity_id ? ` · ${event.entity_id}` : ''}</small><small>Acteur : {event.actor_id ?? 'système'}</small></span><time dateTime={event.occurred_at}>{new Intl.DateTimeFormat('fr', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(event.occurred_at))}</time></div>)}</div> : <Empty>Aucun événement enregistré.</Empty>}</section>
  </main>
}
