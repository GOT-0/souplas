import Link from 'next/link'
import { redirect } from 'next/navigation'
import { has, protectedApi, type Overview } from '@/lib/private-api'
import { requireMe } from '@/lib/workspace'
import { PageHead } from '../workspace-ui'

function total(items: Record<string, number>): number { return Object.values(items).reduce((sum, count) => sum + count, 0) }

export default async function AdministrationPage() {
  const me = await requireMe()
  if (!['analytics.read', 'comments.moderate', 'audit.read'].some(permission => has(me, permission))) redirect('/redaction')
  const overview = has(me, 'analytics.read') ? await protectedApi<Overview>('/analytics/overview') : null
  const cards = [
    { href: '/redaction/equipe', title: 'Comptes et rôles', description: 'Activer les inscriptions et gérer les accès.', permission: 'users.read' },
    { href: '/redaction/administration/moderation', title: 'Modération', description: 'Examiner les commentaires et les signalements.', permission: 'comments.moderate' },
    { href: '/redaction/administration/audit', title: 'Journal d’audit', description: 'Suivre les actions importantes sur la plateforme.', permission: 'audit.read' },
  ]
  return <main><PageHead section="Pilotage" title="Administration" description="Les opérations essentielles de SouPlas, selon vos permissions." />
    {overview && <section className="admin-stats" aria-label="Indicateurs"><div><strong>{total(overview.users)}</strong><span>Comptes</span></div><div><strong>{total(overview.publications)}</strong><span>Publications</span></div><div><strong>{overview.comments.pending ?? 0}</strong><span>Commentaires en attente</span></div><div><strong>{overview.community_reports.open ?? 0}</strong><span>Signalements ouverts</span></div></section>}
    <div className="dashboard-grid">{cards.filter(card => has(me, card.permission)).map((card, index) => <Link href={card.href} className="dashboard-card" key={card.href}><span className="card-index">{String(index + 1).padStart(2, '0')} / ADMINISTRATION</span><h2>{card.title}</h2><p>{card.description}</p><span className="card-arrow">Ouvrir ↗</span></Link>)}</div>
  </main>
}
