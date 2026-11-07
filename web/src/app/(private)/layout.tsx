import type { Metadata } from 'next'
import Link from 'next/link'
import '../globals.css'
import './private.css'

export const metadata: Metadata = { title: 'Espace SouPlas', robots: { index: false, follow: false } }

export default function PrivateRoot({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="fr"><body className="private-body">
    <header className="private-topbar"><Link className="private-brand" href="/fr">SouPlas<span> / studio</span></Link><Link href="/fr">Voir le site public ↗</Link></header>
    {children}
  </body></html>
}
