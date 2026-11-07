import Link from 'next/link'
import { AccountFrame, AccountNotice } from '../account-ui'
import { login } from '../actions'

export default function LoginPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  return <AccountFrame eyebrow="Votre espace" title="Bienvenue sur SouPlas." description="Connectez-vous pour retrouver votre compte et, si votre rôle le permet, accéder à la rédaction.">
    <h2>Connexion</h2><AccountNotice searchParams={searchParams} />
    <form action={login} className="stack-form">
      <label>Adresse email<input name="email" type="email" autoComplete="email" required /></label>
      <label>Mot de passe<input name="password" type="password" autoComplete="current-password" required /></label>
      <label>Code de double authentification <small>(si activée)</small><input name="mfa_code" type="text" inputMode="numeric" autoComplete="one-time-code" /></label>
      <button type="submit" className="primary-button">Se connecter <span>→</span></button>
    </form>
    <div className="account-links"><Link href="/compte/mot-de-passe">Mot de passe oublié ?</Link><Link href="/compte/inscription">Créer un compte</Link></div>
  </AccountFrame>
}
