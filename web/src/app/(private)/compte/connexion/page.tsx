import Link from 'next/link'
import { AccountFrame, AccountNotice } from '../account-ui'
import { login } from '../actions'
import { safeArticleReturn } from '@/lib/article-return'

export default async function LoginPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const params = await searchParams
  const returnTo = safeArticleReturn(typeof params.next === 'string' ? params.next : '')
  return <AccountFrame eyebrow="Votre espace" title="Bienvenue sur SouPlas." description="Connectez-vous pour retrouver votre compte et, si votre rôle le permet, accéder à la rédaction.">
    <div className="login-heading"><span>01 / Accès au compte</span><h2>Connexion</h2><p>Entrez vos identifiants pour continuer.</p></div><AccountNotice searchParams={searchParams} />
    <form action={login} className="stack-form login-form">
      {returnTo ? <input type="hidden" name="next" value={returnTo} /> : null}
      <label>Adresse email<input name="email" type="email" autoComplete="email" required /></label>
      <label>Mot de passe<input name="password" type="password" autoComplete="current-password" required /></label>
      <button type="submit" className="primary-button">Se connecter <span>→</span></button>
    </form>
    <div className="account-links"><Link className="account-links__forgot" href="/compte/mot-de-passe">Mot de passe oublié ?</Link><Link href={returnTo ? `/compte/inscription?next=${encodeURIComponent(returnTo)}` : '/compte/inscription'}>Créer un compte</Link><Link href="/compte/verification">Vérifier mon adresse</Link></div>
  </AccountFrame>
}
