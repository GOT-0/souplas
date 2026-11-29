import Link from 'next/link'
import { AccountFrame, AccountNotice } from '../account-ui'
import { resend, verify } from '../actions'
import { TokenField } from '../token-field'
import { safeArticleReturn } from '@/lib/article-return'

export default async function VerificationPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const params = await searchParams
  const next = safeArticleReturn(typeof params.next === 'string' ? params.next : '')
  return <AccountFrame eyebrow="Sécurité du compte" title="Vérifiez votre adresse." description="Ouvrez le lien reçu par email. Il expire après 24 heures et ne peut servir qu’une fois.">
    <h2>Vérification</h2><AccountNotice searchParams={searchParams} />
    <form action={verify} className="stack-form">{next ? <input type="hidden" name="next" value={next} /> : null}<TokenField label="Jeton de vérification" /><button className="primary-button">Vérifier mon adresse <span>→</span></button></form>
    <div className="form-divider">Renvoyer un email</div><form action={resend} className="stack-form">{next ? <input type="hidden" name="next" value={next} /> : null}<label>Adresse email<input name="email" type="email" required /></label><button className="secondary-button">Renvoyer</button></form>
    <div className="account-links"><Link href="/compte/connexion">Retour à la connexion</Link></div>
  </AccountFrame>
}
