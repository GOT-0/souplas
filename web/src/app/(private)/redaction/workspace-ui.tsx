import Link from 'next/link'

export async function Notice({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const params = await searchParams
  if (params.erreur) return <p className="form-notice form-notice--error" role="alert">{String(params.erreur)}</p>
  if (params.succes) return <p className="form-notice" role="status">Modifications enregistrées.</p>
  return null
}

export function PageHead({ section, title, description, action }: { section: string; title: string; description: string; action?: React.ReactNode }) {
  return <div className="workspace-heading"><div><p className="eyebrow">{section}</p><h1>{title}</h1><p>{description}</p></div>{action}</div>
}

export function Empty({ children }: { children: React.ReactNode }) { return <div className="workspace-empty">{children}</div> }

export function ListRow({ href, title, meta, status }: { href: string; title: string; meta: string; status: string }) {
  return <Link className="workspace-row" href={href}><span><strong>{title}</strong><small>{meta}</small></span><span className="status-pill">{status}</span><span aria-hidden="true">↗</span></Link>
}

export function Back({ href, children }: { href: string; children: React.ReactNode }) { return <Link className="workspace-back" href={href}>← {children}</Link> }
