import Link from 'next/link'
import { redirect } from 'next/navigation'
import { AccountFrame } from '../account-ui'
import { logout } from '../actions'
import { canEnter, requireMe } from '@/lib/workspace'

export default async function AccessPage() {
  const me = await requireMe()
  if (canEnter(me)) redirect('/redaction')
  return <AccountFrame eyebrow="Compte actif" title="Votre compte est prêt." description="Votre compte lecteur est actif. Un administrateur peut vous attribuer un rôle de rédaction si vous rejoignez l’équipe.">
    <h2>Accès lecteur</h2><p>Vous pouvez consulter le journal public et suivre les commentaires soumis à la modération. Les fonctions de rédaction nécessitent une invitation de l’équipe.</p><div className="account-links"><Link href="/fr">Lire SouPlas</Link><Link href="/compte/commentaires">Mes commentaires</Link><form action={logout.bind(null, me.preferred_language ?? 'fr')}><button className="text-button">Se déconnecter</button></form></div>
  </AccountFrame>
}
