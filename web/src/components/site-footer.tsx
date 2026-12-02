import Link from 'next/link'
import Image from 'next/image'

import type { Language } from '@/lib/locale'
import { institutionalLabels, institutionalSlugs } from '@/lib/institutional'
import { rubrics, taxonomyLabel } from '@/lib/taxonomy'

export function SiteFooter({ language }: { language: Language }) {
  return (
    <footer className="site-footer">
      <div className="site-footer__brand"><Link href={`/${language}`} aria-label="SouPlas"><Image src="/brand/souplas-wordmark-red.png" alt="SouPlas" width={1945} height={809} unoptimized /></Link><p>{language === 'ht' ? 'Nouvèl ki pi pre ou.' : language === 'en' ? 'The news close to you.' : 'L’actualité au plus près de vous.'}</p></div>
      <nav className="site-footer__nav" aria-label={language === 'ht' ? 'Navigasyon' : language === 'en' ? 'Navigation' : 'Navigation'}>
        <div><span className="site-footer__heading">{language === 'en' ? 'News by area' : language === 'ht' ? 'Nouvèl pa zòn' : 'Actualités par périmètre'}</span>{(['regional', 'national', 'international'] as const).map((scope, index) => <Link key={scope} href={`/${language}/actualites/${scope}`}>{language === 'en' ? ['Regional', 'National', 'International'][index] : language === 'ht' ? ['Rejyonal', 'Nasyonal', 'Entènasyonal'][index] : ['Régionale', 'Nationale', 'Internationale'][index]}</Link>)}</div>
        <div><Link className="site-footer__heading" href={`/${language}/articles`}>{language === 'en' ? 'Sections' : language === 'ht' ? 'Rubrik' : 'Rubriques'}</Link>{rubrics.slice(0, 7).map(code => <Link key={code} href={`/${language}/rubriques/${code}`}>{taxonomyLabel(language, code)}</Link>)}</div>
        <div><span className="site-footer__heading">{language === 'en' ? 'More sections' : language === 'ht' ? 'Lòt rubrik' : 'Autres rubriques'}</span>{rubrics.slice(7).map(code => <Link key={code} href={`/${language}/rubriques/${code}`}>{taxonomyLabel(language, code)}</Link>)}</div>
      </nav>
      <div className="site-footer__bottom"><span>© {new Date().getFullYear()} SouPlas</span><div><Link href={`/${language}#newsletter`}>{language === 'ht' ? 'Bilten nouvèl' : language === 'en' ? 'Newsletter' : 'Newsletter'}</Link><Link href="/compte/connexion">{language === 'ht' ? 'Kont lektè' : language === 'en' ? 'Reader account' : 'Espace lecteur'}</Link></div><div>{institutionalSlugs.map(slug => <Link key={slug} href={`/${language}/informations/${slug}`}>{institutionalLabels[language][slug]}</Link>)}</div><div><Link href="/fr">Français</Link><Link href="/ht">Kreyòl</Link><Link href="/en">English</Link></div></div>
    </footer>
  )
}
