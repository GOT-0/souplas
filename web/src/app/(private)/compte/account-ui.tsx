import Link from 'next/link'

export async function AccountNotice({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const params = await searchParams
  if (params.erreur) return <p className="form-notice form-notice--error" role="alert">{String(params.erreur)}</p>
  if (params.envoye) return <p className="form-notice" role="status">Si la demande est applicable, un email sera envoyé. Vérifiez aussi les courriers indésirables.</p>
  if (params.verification) return <p className="form-notice" role="status">Adresse vérifiée. Vous pouvez vous connecter.</p>
  if (params.reinitialise) return <p className="form-notice" role="status">Mot de passe réinitialisé. Connectez-vous.</p>
  return null
}

export function AccountFrame({ eyebrow, title, description, children }: { eyebrow: string; title: string; description: string; children: React.ReactNode }) {
  return <main className="account-frame"><div className="account-intro"><p className="eyebrow">{eyebrow}</p><h1>{title}</h1><p>{description}</p><Link href="/fr">← Retour au journal</Link></div><section className="account-card">{children}</section></main>
}
