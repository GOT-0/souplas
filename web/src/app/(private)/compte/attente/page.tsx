import Link from 'next/link'
import { AccountFrame } from '../account-ui'

export default function PendingPage() {
  return <AccountFrame eyebrow="Inscription reçue" title="Votre compte est en attente." description="Un administrateur doit activer votre compte avant votre première connexion.">
    <h2>Que faire maintenant ?</h2>
    <p>Une fois votre compte activé, connectez-vous avec l’adresse et le mot de passe choisis.</p>
    <div className="account-links"><Link href="/compte/connexion">Aller à la connexion</Link></div>
  </AccountFrame>
}
