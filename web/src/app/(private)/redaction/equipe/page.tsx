import { redirect } from 'next/navigation'
import { has, protectedApi, type UserRecord } from '@/lib/private-api'
import { requireMe } from '@/lib/workspace'
import { workspaceAction } from '../actions'
import { Empty, Notice, PageHead } from '../workspace-ui'

const roleLabels: Record<string, string> = {
  reader: 'Lecteur', reporter: 'Reporter', translator: 'Traducteur',
  editor: 'Rédacteur', admin: 'Admin', super_admin: 'Super Admin',
}

export default async function TeamPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const me = await requireMe()
  if (!has(me, 'users.read')) redirect('/redaction')
  const params = await searchParams
  const query = typeof params.q === 'string' ? params.q.slice(0, 100) : ''
  const users = await protectedApi<UserRecord[]>(`/identity/users?limit=100&query=${encodeURIComponent(query)}`)
  const assignableRoles = has(me, 'super_admin.manage') ? ['reporter', 'translator', 'editor', 'admin', 'super_admin'] : ['reporter', 'translator', 'editor', 'admin']
  return <main>
    <PageHead section="Administration / accès" title="Équipe et comptes" description="Gérez les rôles de rédaction et les anciens comptes encore en attente." />
    <Notice searchParams={searchParams} />
    <section className="workspace-panel">
      <form className="search-form" method="get"><label>Rechercher par nom ou email<input name="q" defaultValue={query} /></label><button className="secondary-button">Rechercher</button></form>
      <div className="team-list">{users.length ? users.map(user => <article className="team-card" key={user.id}>
        <div><h2>{user.display_name}</h2><p>{user.email}</p><small>{user.status === 'pending' ? 'En attente' : 'Actif'} · {user.email_verified ? 'email vérifié' : user.admin_approved ? 'activation administrateur' : 'email non vérifié'}</small><p className="role-list">{user.roles.map(role => <span className="status-pill" key={role}>{roleLabels[role] ?? role}</span>)}</p></div>
        <div className="team-actions">
          {user.status === 'pending' && has(me, 'users.activate') && <form action={workspaceAction}><input type="hidden" name="kind" value="user-activate" /><input type="hidden" name="user_id" value={user.id} /><button className="primary-button">Activer le compte</button></form>}
          {user.status === 'active' && has(me, 'roles.assign') && <form action={workspaceAction} className="inline-form"><input type="hidden" name="kind" value="role-assign" /><input type="hidden" name="user_id" value={user.id} /><select name="role_code" aria-label={`Rôle à attribuer à ${user.display_name}`}>{assignableRoles.filter(role => !user.roles.includes(role)).map(role => <option key={role} value={role}>{roleLabels[role] ?? role}</option>)}</select><button className="secondary-button" disabled={assignableRoles.every(role => user.roles.includes(role))}>Attribuer</button></form>}
          {has(me, 'roles.revoke') && <form action={workspaceAction} className="inline-form"><input type="hidden" name="kind" value="role-revoke" /><input type="hidden" name="user_id" value={user.id} /><select name="role_code" aria-label={`Rôle à révoquer pour ${user.display_name}`}>{user.roles.filter(role => role !== 'reader' && (role !== 'super_admin' || has(me, 'super_admin.manage'))).map(role => <option key={role} value={role}>{roleLabels[role] ?? role}</option>)}</select><button className="text-button" disabled={!user.roles.some(role => role !== 'reader' && (role !== 'super_admin' || has(me, 'super_admin.manage')))}>Révoquer</button></form>}
        </div>
      </article>) : <Empty>Aucun compte trouvé.</Empty>}</div>
    </section>
  </main>
}
