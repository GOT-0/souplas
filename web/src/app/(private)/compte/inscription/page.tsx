import Link from 'next/link'
import { AccountFrame, AccountNotice } from '../account-ui'
import { register } from '../actions'
import { safeArticleReturn } from '@/lib/article-return'

export default async function RegisterPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const params = await searchParams
  const next = safeArticleReturn(typeof params.next === 'string' ? params.next : '')
  return <AccountFrame eyebrow="Rejoindre SouPlas" title="Une place pour chaque voix." description="Créez votre compte lecteur. Les droits de rédaction sont attribués séparément par un administrateur.">
    <h2>Créer un compte</h2><AccountNotice searchParams={searchParams} />
    <form action={register} className="stack-form">
      {next ? <input type="hidden" name="next" value={next} /> : null}
      <label>Nom complet<input name="display_name" maxLength={100} autoComplete="name" required /></label>
      <label>Adresse email<input name="email" type="email" autoComplete="email" required /></label>
      <label>Mot de passe <small>(12 caractères minimum)</small><input name="password" type="password" minLength={12} maxLength={128} autoComplete="new-password" required /></label>
      <label>Confirmer le mot de passe<input name="confirm_password" type="password" minLength={12} maxLength={128} autoComplete="new-password" required /></label>
      <button type="submit" className="primary-button">Créer mon compte <span>→</span></button>
    </form><p className="fine-print">Après l’inscription, connectez-vous avec votre adresse email et votre mot de passe. Si le service email est configuré, vous pourrez aussi vérifier votre adresse.</p>
    <div className="account-links"><Link href={next ? `/compte/connexion?next=${encodeURIComponent(next)}` : '/compte/connexion'}>Déjà inscrit ? Se connecter</Link></div>
  </AccountFrame>
}
