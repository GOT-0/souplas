import Link from 'next/link'
import { redirect } from 'next/navigation'
import { has } from '@/lib/private-api'
import { canEnter, requireMe } from '@/lib/workspace'
import { logout } from '../compte/actions'

export default async function WorkspaceLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  const me = await requireMe()
  if (me.mfa_required) redirect('/compte/mfa')
  if (!canEnter(me)) redirect('/compte/acces')
  return <div className="workspace-shell"><aside className="workspace-sidebar"><div><p className="workspace-kicker">Espace de travail</p><nav aria-label="Rédaction"><Link href="/redaction">Vue d’ensemble</Link>{has(me, 'reporting.propose') && <Link href="/redaction/propositions">Propositions</Link>}{(has(me, 'reporting.read_own') || has(me, 'reporting.read_all')) && <Link href="/redaction/rapports">Rapports</Link>}{has(me, 'publications.read') && <Link href="/redaction/publications">Publications</Link>}{(has(me, 'media.read_own') || has(me, 'media.read_all')) && <Link href="/redaction/medias">Médias</Link>}{has(me, 'users.read') && <Link href="/redaction/equipe">Équipe et rôles</Link>}{(has(me, 'analytics.read') || has(me, 'comments.moderate') || has(me, 'audit.read')) && <Link href="/redaction/administration">Administration</Link>}</nav></div><div className="workspace-account"><strong>{me.display_name}</strong><span>{me.email}</span><form action={logout}><button className="text-button">Se déconnecter ↗</button></form></div></aside><div className="workspace-content">{children}</div></div>
}
