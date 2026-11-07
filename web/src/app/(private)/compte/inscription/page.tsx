import Link from 'next/link'
import { AccountFrame, AccountNotice } from '../account-ui'
import { register } from '../actions'

export default function RegisterPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  return <AccountFrame eyebrow="Rejoindre SouPlas" title="Une place pour chaque voix." description="Créez votre compte lecteur. Les droits de rédaction sont attribués séparément par un administrateur.">
    <h2>Créer un compte</h2><AccountNotice searchParams={searchParams} />
    <form action={register} className="stack-form">
      <label>Nom affiché<input name="display_name" maxLength={100} autoComplete="name" required /></label>
      <label>Adresse email<input name="email" type="email" autoComplete="email" required /></label>
      <label>Mot de passe <small>(12 caractères minimum)</small><input name="password" type="password" minLength={12} maxLength={128} autoComplete="new-password" required /></label>
      <button type="submit" className="primary-button">Créer mon compte <span>→</span></button>
    </form><p className="fine-print">Un administrateur activera votre compte après l’inscription. La vérification par email sera proposée plus tard.</p>
    <div className="account-links"><Link href="/compte/connexion">Déjà inscrit ? Se connecter</Link></div>
  </AccountFrame>
}
