import Link from 'next/link'
import { redirect } from 'next/navigation'
import { has, protectedApi, type Overview } from '@/lib/private-api'
import { requireMe } from '@/lib/workspace'
import { PageHead } from '../workspace-ui'

function total(items: Record<string, number>): number { return Object.values(items).reduce((sum, count) => sum + count, 0) }

export default async function AdministrationPage() {
  const me = await requireMe()
  if (!['analytics.read', 'comments.moderate', 'audit.read', 'newsletter.subscribers.read'].some(permission => has(me, permission))) redirect('/redaction')
  const overview = has(me, 'analytics.read') ? await protectedApi<Overview>('/analytics/overview') : null
  const cards = [
    { href: '/redaction/equipe', title: 'Comptes et rôles', description: 'Activer les inscriptions et gérer les accès.', permission: 'users.read' },
    { href: '/redaction/administration/moderation', title: 'Modération', description: 'Examiner les commentaires et les signalements.', permission: 'comments.moderate' },
    { href: '/redaction/administration/audit', title: 'Journal d’audit', description: 'Suivre les actions importantes sur la plateforme.', permission: 'audit.read' },
    { href: '/redaction/administration/statistiques', title: 'Statistiques', description: 'Explorer les vues d’articles, impressions et clics par période.', permission: 'analytics.read' },
    { href: '/redaction/administration/abonnements', title: 'Abonnements newsletter', description: 'Filtrer les abonnements et consulter l’historique du consentement.', permission: 'newsletter.subscribers.read' },
  ]
  return <main className="admin-home"><PageHead section="Pilotage" title="Administration" description="Les opérations essentielles de SouPlas, selon vos permissions." />
    {overview && <section className="admin-stats" aria-label="Indicateurs"><div><strong>{total(overview.users)}</strong><span>Comptes</span></div><div><strong>{total(overview.publications)}</strong><span>Publications</span></div><div><strong>{overview.comments.pending ?? 0}</strong><span>Commentaires en attente</span></div><div><strong>{overview.community_reports.open ?? 0}</strong><span>Signalements ouverts</span></div></section>}
    <section className="admin-directory" aria-labelledby="admin-directory-title"><div className="admin-directory__heading"><h2 id="admin-directory-title">Outils de pilotage</h2><span>{cards.filter(card => has(me, card.permission)).length} espaces disponibles</span></div><div className="admin-directory__list">{cards.filter(card => has(me, card.permission)).map((card, index) => <Link href={card.href} className="admin-directory__link" key={card.href}><span className="admin-directory__number">{String(index + 1).padStart(2, '0')}</span><span><strong>{card.title}</strong><small>{card.description}</small></span><span className="admin-directory__arrow" aria-hidden="true">↗</span></Link>)}</div></section>
  </main>
}
