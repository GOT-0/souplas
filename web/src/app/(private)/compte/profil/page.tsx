import Link from 'next/link'
import { canEnter, requireMe } from '@/lib/workspace'

export default async function ProfilePage() {
  const me = await requireMe('/compte/commentaires')
  const studio = canEnter(me)
  return <main className="account-overview">
    <nav className="account-overview__breadcrumb" aria-label="Fil d’Ariane"><Link href="/fr">SouPlas</Link><span aria-hidden="true">/</span><span>Mon profil</span></nav>
    <header className="account-overview__heading"><div><p className="eyebrow">Votre compte</p><h1>Mon profil</h1><p>Vos informations et vos accès SouPlas, réunis au même endroit.</p></div><Link href="/compte/parametres">Paramètres du compte <span aria-hidden="true">→</span></Link></header>
    <div className="account-overview__grid">
      <section className="account-overview__card account-overview__identity" aria-labelledby="profile-identity"><div className="account-overview__avatar" aria-hidden="true">{me.display_name.trim().charAt(0).toLocaleUpperCase('fr')}</div><div><h2 id="profile-identity">{me.display_name}</h2><p>{me.email}</p><span className="account-overview__status">{me.email_verified ? 'Adresse vérifiée' : 'Adresse à vérifier'}</span></div></section>
      <section className="account-overview__card" aria-labelledby="profile-details"><h2 id="profile-details">Informations du compte</h2><dl className="account-overview__facts"><div><dt>Nom affiché</dt><dd>{me.display_name}</dd></div><div><dt>Adresse électronique</dt><dd>{me.email}</dd></div><div><dt>Accès</dt><dd>{studio ? 'Rédaction et espace lecteur' : 'Espace lecteur'}</dd></div></dl></section>
    </div>
    <section className="account-overview__links" aria-label="Accès rapides"><Link href="/compte/commentaires"><strong>Mes commentaires</strong><span>Retrouvez vos échanges et vos signalements.</span><b aria-hidden="true">↗</b></Link>{studio ? <Link href="/redaction"><strong>Espace rédaction</strong><span>Reprenez votre travail éditorial.</span><b aria-hidden="true">↗</b></Link> : null}</section>
  </main>
}
