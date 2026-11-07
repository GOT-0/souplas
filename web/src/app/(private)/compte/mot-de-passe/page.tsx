import Link from 'next/link'
import { AccountFrame, AccountNotice } from '../account-ui'
import { forgot } from '../actions'

export default function ForgotPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  return <AccountFrame eyebrow="Sécurité du compte" title="Reprenez l’accès." description="Indiquez l’adresse liée à votre compte. Un email permettra de choisir un nouveau mot de passe.">
    <h2>Mot de passe oublié</h2><AccountNotice searchParams={searchParams} />
    <form action={forgot} className="stack-form"><label>Adresse email<input name="email" type="email" autoComplete="email" required /></label><button className="primary-button">Envoyer les instructions <span>→</span></button></form>
    <div className="account-links"><Link href="/compte/reinitialisation">J’ai déjà un jeton</Link><Link href="/compte/connexion">Retour</Link></div>
  </AccountFrame>
}
