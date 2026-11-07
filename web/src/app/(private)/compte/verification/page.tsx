import Link from 'next/link'
import { AccountFrame, AccountNotice } from '../account-ui'
import { resend, verify } from '../actions'

export default function VerificationPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  return <AccountFrame eyebrow="Sécurité du compte" title="Vérifiez votre adresse." description="Copiez le jeton reçu par email. Il expire après 24 heures et ne peut servir qu’une fois.">
    <h2>Vérification</h2><AccountNotice searchParams={searchParams} />
    <form action={verify} className="stack-form"><label>Jeton de vérification<input name="token" minLength={20} autoComplete="off" required /></label><button className="primary-button">Vérifier mon adresse <span>→</span></button></form>
    <div className="form-divider">Renvoyer un email</div><form action={resend} className="stack-form"><label>Adresse email<input name="email" type="email" required /></label><button className="secondary-button">Renvoyer</button></form>
    <div className="account-links"><Link href="/compte/connexion">Retour à la connexion</Link></div>
  </AccountFrame>
}
