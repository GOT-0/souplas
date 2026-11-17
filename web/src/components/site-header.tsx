import Link from 'next/link'
import Image from 'next/image'

import { copy, languages, type Language } from '@/lib/locale'

export function SiteHeader({ language }: { language: Language }) {
  return (
    <header className="site-header">
      <div className="site-topline"><div className="site-topline__inner"><span>{language === 'ht' ? 'Nouvèl ki pi pre ou' : language === 'en' ? 'The news close to you' : 'L’actualité au plus près de vous'}</span><Link href={`/${language}#newsletter`}>{language === 'ht' ? 'Bilten nouvèl' : language === 'en' ? 'Newsletter' : 'La newsletter'} <span aria-hidden="true">↗</span></Link></div></div>
      <div className="site-header__inner">
        <Link className="wordmark" href={`/${language}`} aria-label="SouPlas">
          <Image src="/brand/souplas-wordmark-red.png" alt="SouPlas" width={1945} height={809} priority unoptimized />
        </Link>
        <nav className="site-nav" aria-label={language === 'en' ? 'Main navigation' : 'Navigation principale'}>
          <Link className="site-nav__home" href={`/${language}`}>{copy[language].home}</Link>
          <Link href={`/${language}#latest`}>{language === 'ht' ? 'Dènye nouvèl' : language === 'en' ? 'Latest' : 'À la une'}</Link>
          <Link href={`/${language}#featured`}>{language === 'ht' ? 'Dekouvri' : language === 'en' ? 'Featured' : 'Sélection'}</Link>
          <Link className="site-nav__account" href="/compte/connexion">{language === 'en' ? 'Sign in' : language === 'ht' ? 'Konekte' : 'Connexion'}</Link>
          <span className="site-nav__divider" aria-hidden="true" />
          <span className="site-nav__languages" aria-label="Langues">
            {languages.map((option) => (
              <Link
                key={option}
                href={`/${option}`}
                hrefLang={option}
                lang={option}
                aria-current={option === language ? 'true' : undefined}
                className={option === language ? 'is-active' : undefined}
              >
                {option.toUpperCase()}
              </Link>
            ))}
          </span>
        </nav>
      </div>
    </header>
  )
}
