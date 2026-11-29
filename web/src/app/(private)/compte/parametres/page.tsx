import Link from 'next/link'
import { canEnter, requireMe } from '@/lib/workspace'

export default async function AccountSettingsPage() {
  const me = await requireMe('/compte/commentaires')
  return <main className="account-overview">
    <nav className="account-overview__breadcrumb" aria-label="Fil d’Ariane"><Link href="/compte/profil">Mon profil</Link><span aria-hidden="true">/</span><span>Paramètres</span></nav>
    <header className="account-overview__heading"><div><p className="eyebrow">Votre compte</p><h1>Paramètres du compte</h1><p>Retrouvez les informations de connexion et les options de sécurité de votre compte.</p></div><Link href="/compte/profil">Voir mon profil <span aria-hidden="true">→</span></Link></header>
    <div className="account-overview__grid">
      <section className="account-overview__card" aria-labelledby="settings-email"><h2 id="settings-email">Adresse électronique</h2><p className="account-overview__value">{me.email}</p><span className="account-overview__status">{me.email_verified ? 'Adresse vérifiée' : 'Vérification en attente'}</span>{!me.email_verified ? <p><Link className="account-overview__action" href="/compte/verification">Vérifier mon adresse <span aria-hidden="true">→</span></Link></p> : null}</section>
      <section className="account-overview__card" aria-labelledby="settings-security"><h2 id="settings-security">Sécurité</h2><p>Un lien de réinitialisation permet de choisir un nouveau mot de passe.</p><Link className="account-overview__action" href="/compte/mot-de-passe">Réinitialiser mon mot de passe <span aria-hidden="true">→</span></Link></section>
    </div>
    <section className="account-overview__links" aria-label="Autres espaces"><Link href="/compte/commentaires"><strong>Mes commentaires</strong><span>Consultez vos échanges sur les articles.</span><b aria-hidden="true">↗</b></Link>{canEnter(me) ? <Link href="/redaction"><strong>Espace rédaction</strong><span>Accédez à vos outils éditoriaux.</span><b aria-hidden="true">↗</b></Link> : null}</section>
  </main>
}
