import Link from 'next/link'
import { AccountFrame, AccountNotice } from '../account-ui'
import { reset } from '../actions'
import { TokenField } from '../token-field'

export default function ResetPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  return <AccountFrame eyebrow="Sécurité du compte" title="Choisissez un nouveau mot de passe." description="Le jeton reçu par email expire après 30 minutes et ne peut servir qu’une fois.">
    <h2>Réinitialisation</h2><AccountNotice searchParams={searchParams} />
    <form action={reset} className="stack-form"><TokenField label="Jeton de réinitialisation" /><label>Nouveau mot de passe<input name="password" type="password" minLength={12} maxLength={128} autoComplete="new-password" required /></label><label>Confirmer le nouveau mot de passe<input name="confirm_password" type="password" minLength={12} maxLength={128} autoComplete="new-password" required /></label><button className="primary-button">Enregistrer <span>→</span></button></form>
    <div className="account-links"><Link href="/compte/connexion">Retour à la connexion</Link></div>
  </AccountFrame>
}
