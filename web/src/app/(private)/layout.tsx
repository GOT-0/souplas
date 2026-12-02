import type { Metadata } from 'next'
import Image from 'next/image'
import Link from 'next/link'
import '../globals.css'
import './private.css'
import './account-refonte.css'

export const metadata: Metadata = { title: 'Espace SouPlas', robots: { index: false, follow: false } }

export default function PrivateRoot({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="fr"><body className="private-body">
    <header className="private-topbar"><Link className="private-brand" href="/fr" aria-label="SouPlas, accueil"><Image src="/brand/souplas-wordmark-red.png" alt="SouPlas" width={1945} height={809} priority unoptimized /><span>Studio</span></Link><Link href="/fr">Voir le site public ↗</Link></header>
    {children}
  </body></html>
}
