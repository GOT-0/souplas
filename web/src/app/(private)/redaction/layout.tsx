import Link from 'next/link'
import { redirect } from 'next/navigation'
import { has } from '@/lib/private-api'
import { canEnter, requireMe } from '@/lib/workspace'
import { logout } from '../compte/actions'

export default async function WorkspaceLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  const me = await requireMe()
  if (!canEnter(me)) redirect('/compte/acces')
  return <div className="workspace-shell"><aside className="workspace-sidebar"><div><p className="workspace-kicker">Espace de travail</p><nav aria-label="Rédaction">{has(me, 'contact.read') && <Link href="/redaction/contacts">Messages à la rédaction</Link>}<Link href="/redaction">Vue d’ensemble</Link>{(has(me, 'reporting.propose') || has(me, 'reporting.read_own') || has(me, 'reporting.read_all')) && <Link href="/redaction/propositions">Propositions</Link>}{(has(me, 'reporting.read_own') || has(me, 'reporting.read_all')) && <Link href="/redaction/rapports">Rapports</Link>}{has(me, 'publications.read') && <Link href="/redaction/publications">Publications</Link>}{has(me, 'translations.read_assigned') && <Link href="/redaction/traductions">Traductions attribuées</Link>}{(has(me, 'translations.read_assigned') || has(me, 'publications.read')) && <Link href="/redaction/notifications">Notifications</Link>}{(has(me, 'media.read_own') || has(me, 'media.read_all')) && <Link href="/redaction/medias">Médias</Link>}{has(me, 'newsletter.read') && <Link href="/redaction/newsletter">Newsletter</Link>}{has(me, 'advertising.read') && <Link href="/redaction/publicite">Publicité</Link>}{has(me, 'users.read') && <Link href="/redaction/equipe">Équipe et rôles</Link>}{(has(me, 'analytics.read') || has(me, 'comments.moderate') || has(me, 'audit.read') || has(me, 'newsletter.subscribers.read')) && <Link href="/redaction/administration">Administration</Link>}</nav></div><div className="workspace-account"><strong>{me.display_name}</strong><span>{me.email}</span><form action={logout.bind(null, me.preferred_language ?? 'fr')}><button className="text-button">Se déconnecter ↗</button></form></div></aside><div className="workspace-content">{children}</div></div>
}
