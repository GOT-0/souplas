import Link from 'next/link'

export async function AccountNotice({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const params = await searchParams
  if (params.erreur) return <p className="form-notice form-notice--error" role="alert">{String(params.erreur)}</p>
  if (params.inscription) return <p className="form-notice" role="status">Si le compte vient d’être créé, vous pouvez vous connecter avec votre adresse email et votre mot de passe.</p>
  if (params.smtp === '0') return <p className="form-notice form-notice--error" role="alert">Le service email n’est pas encore configuré. Le lien ne peut pas être envoyé pour le moment. Réessayez après la configuration SMTP.</p>
  if (params.envoye) return <p className="form-notice" role="status">Si la demande est applicable, un email sera envoyé. Vérifiez aussi les courriers indésirables.</p>
  if (params.verification) return <p className="form-notice" role="status">Adresse vérifiée. Vous pouvez vous connecter.</p>
  if (params.reinitialise) return <p className="form-notice" role="status">Mot de passe réinitialisé. Connectez-vous.</p>
  if (params.email_change) return <p className="form-notice" role="status">Nouvelle adresse confirmée. Reconnectez-vous avec cette adresse.</p>
  return null
}

export function AccountFrame({ eyebrow, title, description, children }: { eyebrow: string; title: string; description: string; children: React.ReactNode }) {
  return <main className="account-frame"><div className="account-intro"><p className="eyebrow">{eyebrow}</p><h1>{title}</h1><p>{description}</p><Link href="/fr">← Retour au journal</Link></div><section className="account-card">{children}</section></main>
}
