import Link from 'next/link'

import { copy, languages, type Language } from '@/lib/locale'

export function SiteHeader({ language }: { language: Language }) {
  return (
    <header className="site-header">
      <div className="site-header__inner">
        <Link className="wordmark" href={`/${language}`} aria-label="SouPlas">
          SouPlas
        </Link>
        <nav className="site-nav" aria-label={language === 'en' ? 'Main navigation' : 'Navigation principale'}>
          <Link className="site-nav__home" href={`/${language}`}>{copy[language].home}</Link>
          <span className="site-nav__divider" aria-hidden="true" />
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
