import Link from 'next/link'
import { redirect } from 'next/navigation'
import { has, protectedApi, type EditorialNotification } from '@/lib/private-api'
import { requireMe } from '@/lib/workspace'
import { Empty, PageHead } from '../workspace-ui'

const labels: Record<string, string> = {
  'publication.submitted': 'Article à examiner',
  'publication.approved': 'Article approuvé',
  'publication.changes_requested': 'Corrections demandées',
  'publication.rejected': 'Article refusé',
  'publication.published': 'Article publié',
  'publication.withdrawn': 'Article archivé',
  'translation.assigned': 'Traduction attribuée',
  'translation.submitted': 'Traduction à examiner',
  'translation.approved': 'Traduction approuvée',
  'translation.changes_requested': 'Traduction à corriger',
  'translation.rejected': 'Traduction refusée',
  'translation.published': 'Traduction publiée',
  'translation.withdrawn': 'Traduction retirée',
  'translation.reopened': 'Traduction rouverte',
  'withdrawal.pending': 'Demande de retrait',
  'withdrawal.accepted': 'Retrait accepté',
  'withdrawal.refused': 'Retrait refusé',
}

export default async function NotificationsPage() {
  const me = await requireMe('/redaction/notifications')
  if (!has(me, 'publications.read') && !has(me, 'translations.read_assigned')) redirect('/redaction')
  const notices = await protectedApi<EditorialNotification[]>('/editorial/notifications', {}, '/redaction/notifications')
  return <main><PageHead section="Rédaction / suivi" title="Notifications internes" description="Décisions et tâches issues du journal éditorial." />
    <section className="workspace-panel">{notices.length ? notices.map((item, index) => {
      const target = has(me, 'publications.read')
        ? `/redaction/publications/${item.publication_id}`
        : `/redaction/traductions/${item.publication_id}/${item.language}`
      return <article className="workspace-row" key={`${item.publication_id}-${item.action}-${item.version}-${index}`}>
        <span><Link href={target}><strong>{labels[item.action] ?? item.action}{item.language ? ` · ${item.language.toUpperCase()}` : ''}</strong></Link><small>{new Intl.DateTimeFormat('fr', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'America/Port-au-Prince' }).format(new Date(item.occurred_at))} · article v{item.version}</small>{item.reason && <p>{item.reason}</p>}</span>
        <Link href={target}>Ouvrir →</Link>
      </article>
    }) : <Empty>Aucune notification pour le moment.</Empty>}</section>
  </main>
}
