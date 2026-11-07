'use client'

import { useActionState } from 'react'
import { confirmMfa, setupMfa, type MFAState } from '../actions'

const initial: MFAState = { error: '' }

export function MFAForms() {
  const [setup, setupAction, setupPending] = useActionState(setupMfa, initial)
  const [confirm, confirmAction, confirmPending] = useActionState(confirmMfa, initial)
  return <div className="mfa-forms">
    <form action={setupAction} className="stack-form"><h2>1. Préparer l’application</h2><p>Entrez votre mot de passe pour obtenir la clé à ajouter dans votre application d’authentification.</p><label>Mot de passe<input name="password" type="password" autoComplete="current-password" required /></label><button className="secondary-button" disabled={setupPending}>Générer la clé</button>{setup.error && <p role="alert" className="form-notice form-notice--error">{setup.error}</p>}</form>
    {setup.uri && <div className="secret-panel"><p>Ajoutez ce lien dans votre application d’authentification. Ne le partagez pas.</p><code>{setup.uri}</code></div>}
    <form action={confirmAction} className="stack-form"><h2>2. Confirmer</h2><label>Code à six chiffres<input name="code" inputMode="numeric" pattern="[0-9]{6}" autoComplete="one-time-code" required /></label><button className="primary-button" disabled={confirmPending}>Activer la protection <span>→</span></button>{confirm.error && <p role="alert" className="form-notice form-notice--error">{confirm.error}</p>}</form>
    {confirm.recovery && <div className="secret-panel"><h3>Codes de récupération</h3><p>Conservez ces codes hors ligne. Ils ne seront plus affichés.</p><ul>{confirm.recovery.map(code => <li key={code}><code>{code}</code></li>)}</ul><a href="/redaction">Continuer vers la rédaction →</a></div>}
  </div>
}
