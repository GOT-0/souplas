import Link from 'next/link'
import { redirect } from 'next/navigation'

import { has, protectedApi } from '@/lib/private-api'
import { requireMe } from '@/lib/workspace'
import { Back, Empty, PageHead } from '../../workspace-ui'

type Subscriber = {
  id: string
  email: string
  language: 'fr' | 'ht' | 'en'
  status: 'pending' | 'active' | 'unsubscribed'
  version: number
  requested_at: string
  confirmed_at: string | null
  unsubscribed_at: string | null
}
type SubscriptionEvent = {
  version: number
  action: string
  details: { language?: string; status?: string; generation?: number }
  occurred_at: string
}
type Query = Record<string, string | string[] | undefined>

const labels = {
  pending: 'En attente', active: 'Actif', unsubscribed: 'Désabonné',
  'subscription.requested': 'Demande reçue',
  'subscription.confirmed': 'Abonnement confirmé',
  'subscription.unsubscribed': 'Désabonnement enregistré',
} as const
const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i

function one(value: string | string[] | undefined): string { return typeof value === 'string' ? value : '' }
function pageNumber(value: string): number { return /^[1-9][0-9]{0,3}$/.test(value) ? Number(value) : 1 }
function date(value: string | null): string {
  return value ? new Intl.DateTimeFormat('fr-FR', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value)) : '—'
}

export default async function SubscriptionsPage({ searchParams }: { searchParams: Promise<Query> }) {
  const me = await requireMe()
  if (!has(me, 'newsletter.subscribers.read')) redirect('/redaction/administration')

  const query = await searchParams
  const status = ['pending', 'active', 'unsubscribed'].includes(one(query.status)) ? one(query.status) : ''
  const language = ['fr', 'ht', 'en'].includes(one(query.language)) ? one(query.language) : ''
  const page = pageNumber(one(query.page))
  const historyId = uuid.test(one(query.history)) ? one(query.history) : ''
  const historyPage = pageNumber(one(query.historyPage))
  const filters = new URLSearchParams()
  if (status) filters.set('status', status)
  if (language) filters.set('language', language)
  const listQuery = new URLSearchParams(filters)
  listQuery.set('limit', '20')
  listQuery.set('offset', String((page - 1) * 20))
  const subscribers = await protectedApi<Subscriber[]>(`/newsletter/subscribers?${listQuery}`)
  const selected = subscribers.find(subscriber => subscriber.id === historyId)
  const events = selected ? await protectedApi<SubscriptionEvent[]>(`/newsletter/subscribers/${selected.id}/events?limit=20&offset=${(historyPage - 1) * 20}`) : []

  function link(nextPage: number, nextHistory = '', nextHistoryPage = 1): string {
    const params = new URLSearchParams(filters)
    if (nextPage > 1) params.set('page', String(nextPage))
    if (nextHistory) params.set('history', nextHistory)
    if (nextHistory && nextHistoryPage > 1) params.set('historyPage', String(nextHistoryPage))
    return `/redaction/administration/abonnements${params.size ? `?${params}` : ''}`
  }

  return <main>
    <Back href="/redaction/administration">Administration</Back>
    <PageHead section="Newsletter" title="Abonnements" description="Consultez les demandes, les confirmations et les désabonnements. Les adresses et leur historique sont réservés aux administrateurs." />
    <form method="get" className="subscription-filters" aria-label="Filtrer les abonnements">
      <label>État<select name="status" defaultValue={status}><option value="">Tous</option><option value="pending">En attente</option><option value="active">Actifs</option><option value="unsubscribed">Désabonnés</option></select></label>
      <label>Langue<select name="language" defaultValue={language}><option value="">Toutes</option><option value="fr">Français</option><option value="ht">Kreyòl</option><option value="en">English</option></select></label>
      <button className="secondary-button">Filtrer</button><Link href="/redaction/administration/abonnements">Effacer les filtres</Link>
    </form>
    <section className="workspace-panel" aria-labelledby="subscriptions-title">
      <h2 id="subscriptions-title">Abonnements affichés</h2>
      {subscribers.length ? <div className="subscription-list">{subscribers.map(subscriber => <article className="subscription-row" key={subscriber.id}>
        <div><strong>{subscriber.email}</strong><p className="admin-meta">{subscriber.language.toUpperCase()} · Demande : {date(subscriber.requested_at)}</p><p className="admin-meta">Confirmation : {date(subscriber.confirmed_at)} · Désabonnement : {date(subscriber.unsubscribed_at)}</p></div>
        <div className="subscription-row-actions"><span className="status-pill">{labels[subscriber.status]}</span><Link href={link(page, subscriber.id)} aria-label={`Historique de ${subscriber.email}`}>Historique</Link></div>
      </article>)}</div> : <Empty>Aucun abonnement pour ces filtres.</Empty>}
      <nav className="reader-pagination" aria-label="Pages des abonnements">{page > 1 ? <Link href={link(page - 1)}>← Précédent</Link> : <span />}{subscribers.length === 20 ? <Link href={link(page + 1)}>Suivant →</Link> : null}</nav>
    </section>
    {selected ? <section className="workspace-panel" aria-labelledby="subscription-history-title">
      <h2 id="subscription-history-title">Historique de {selected.email}</h2>
      <p className="admin-meta">Les changements de consentement sont conservés par l’API.</p>
      {events.length ? <ol className="subscription-events">{events.map(event => <li key={event.version}>
        <strong>{labels[event.action as keyof typeof labels] ?? event.action}</strong>
        <span>Version {event.version} · {date(event.occurred_at)}</span>
        <span>{event.details.language?.toUpperCase() ?? selected.language.toUpperCase()} · {event.details.status && event.details.status in labels ? labels[event.details.status as keyof typeof labels] : event.details.status ?? ''}</span>
      </li>)}</ol> : <Empty>Aucun événement sur cette page.</Empty>}
      <nav className="reader-pagination" aria-label="Pages de l’historique">{historyPage > 1 ? <Link href={link(page, selected.id, historyPage - 1)}>← Précédent</Link> : <span />}{events.length === 20 ? <Link href={link(page, selected.id, historyPage + 1)}>Suivant →</Link> : null}</nav>
    </section> : null}
  </main>
}
