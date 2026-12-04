'use client'

import { useEffect, useRef, useState } from 'react'
import Link from 'next/link'
import { usePathname } from 'next/navigation'

import { copy, languages, type Language } from '@/lib/locale'
import { rubrics, taxonomyLabel } from '@/lib/taxonomy'
import type { Me } from '@/lib/private-api'
import { logout } from '@/app/(private)/compte/actions'
import { accountHref } from '@/lib/account-language'

export function SiteNavigation({ language, me, canAccessStudio = false }: { language: Language; me: Me | null; canAccessStudio?: boolean }) {
  const pathname = usePathname()
  const [articleLanguages, setArticleLanguages] = useState<Partial<Record<Language, string>>>({})
  const [menuOpen, setMenuOpen] = useState(false)
  const profileRef = useRef<HTMLDetailsElement>(null)
  useEffect(() => {
    const encoded = document.querySelector<HTMLElement>('[data-language-paths]')?.dataset.languagePaths
    if (!encoded) { setArticleLanguages({}); return }
    try { setArticleLanguages(JSON.parse(encoded) as Partial<Record<Language, string>>) }
    catch { setArticleLanguages({}) }
  }, [pathname])
  useEffect(() => {
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setMenuOpen(false)
        profileRef.current?.removeAttribute('open')
      }
    }
    const closeOutside = (event: MouseEvent) => {
      if (profileRef.current && !profileRef.current.contains(event.target as Node)) profileRef.current.removeAttribute('open')
    }
    document.addEventListener('keydown', closeOnEscape)
    document.addEventListener('click', closeOutside)
    return () => { document.removeEventListener('keydown', closeOnEscape); document.removeEventListener('click', closeOutside) }
  }, [])
  const homeHref = `/${language}`
  const articlesHref = `/${language}/articles`
  const rubricsHref = `/${language}/rubriques`
  const onArticles = pathname?.startsWith(articlesHref) ?? false
  const onRubrics = pathname?.startsWith(rubricsHref) ?? false
  const languageHref = (option: Language) => {
    if (pathname?.startsWith(`/${language}/articles/`)) return articleLanguages[option]
      ? `/${option}/articles/${articleLanguages[option]}` : `/${option}/articles`
    return pathname?.startsWith(`/${language}`)
      ? `/${option}${pathname.slice(language.length + 1)}` : `/${option}`
  }
  const labels = {
    fr: { articles: 'Articles', news: 'Actualités', rubrics: 'Rubriques', search: 'Rechercher', submit: 'Chercher', scopes: ['Actualité régionale', 'Actualité nationale', 'Actualité internationale'] },
    ht: { articles: 'Atik', news: 'Nouvèl', rubrics: 'Rubrik', search: 'Chèche', submit: 'Chèche', scopes: ['Nouvèl rejyonal', 'Nouvèl nasyonal', 'Nouvèl entènasyonal'] },
    en: { articles: 'Articles', news: 'News', rubrics: 'Sections', search: 'Search', submit: 'Search', scopes: ['Regional news', 'National news', 'International news'] },
  }[language]

  return (<>
    <button className="site-menu-toggle" type="button" aria-controls="site-navigation" aria-expanded={menuOpen} aria-label={menuOpen ? (language === 'en' ? 'Close main menu' : language === 'ht' ? 'Fèmen meni prensipal' : 'Fermer le menu principal') : (language === 'en' ? 'Open main menu' : language === 'ht' ? 'Louvri meni prensipal' : 'Ouvrir le menu principal')} onClick={() => setMenuOpen(!menuOpen)}>
      <span aria-hidden="true" /><span aria-hidden="true" /><span aria-hidden="true" />
    </button>
    <nav id="site-navigation" className={`site-nav${menuOpen ? ' site-nav--open' : ''}`} aria-label={language === 'en' ? 'Main navigation' : 'Navigation principale'} onClick={(event) => { if ((event.target as HTMLElement).closest('a')) setMenuOpen(false) }}>
      <Link
        className="site-nav__home"
        href={homeHref}
        aria-current={pathname === homeHref ? 'page' : undefined}
      >
        {copy[language].home}
      </Link>
      <Link
        href={articlesHref}
        aria-current={onArticles ? 'page' : undefined}
        className={onArticles ? 'site-nav__active' : undefined}
      >
        {labels.articles}
      </Link>
      <details className="site-nav__news" key={`news-${pathname}`}>
        <summary aria-current={pathname?.startsWith(`/${language}/actualites/`) ? 'page' : undefined}>{labels.news}</summary>
        <div className="site-nav__news-menu"><span>{language === 'en' ? 'Geographic area' : language === 'ht' ? 'Zòn jewografik' : 'Périmètre géographique'}</span>{(['regional', 'national', 'international'] as const).map((scope, index) => <Link key={scope} href={`/${language}/actualites/${scope}`}>{labels.scopes[index]}</Link>)}</div>
      </details>
      <details className="site-nav__rubrics" key={`rubrics-${pathname}`}>
        <summary aria-current={onRubrics ? 'page' : undefined}>{labels.rubrics}</summary>
        <div className="site-nav__rubrics-menu">
          {rubrics.map((rubric) => {
            const href = `${rubricsHref}/${rubric}`
            return (
              <Link
                key={rubric}
                href={href}
                aria-current={pathname === href ? 'page' : undefined}
              >
                {taxonomyLabel(language, rubric)}
              </Link>
            )
          })}
        </div>
      </details>
      <form className="site-nav__search" action={articlesHref} method="get" role="search">
        <input
          type="search"
          name="q"
          aria-label={labels.search}
          placeholder={labels.search}
        />
        <button type="submit" aria-label={labels.submit}>
          <span aria-hidden="true">⌕</span>
        </button>
      </form>
      {me ? <details ref={profileRef} className="site-nav__profile" key={`profile-${pathname}`}>
        <summary aria-label={language === 'en' ? 'Account menu' : language === 'ht' ? 'Meni kont' : 'Menu du compte'}>
          {me.avatar_url?.startsWith('/api/v1/auth/avatar/') || me.avatar_url?.startsWith('/api/v1/media/') ? <img src={me.avatar_url} alt="" /> : <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="8" r="3.5"/><path d="M4.5 21a7.5 7.5 0 0 1 15 0"/></svg>}
        </summary>
        <div className="site-nav__profile-menu" onClick={(event) => { if ((event.target as HTMLElement).closest('a, button')) profileRef.current?.removeAttribute('open') }}>
          <span>{me.display_name}</span>
          {canAccessStudio ? <Link className="site-nav__studio-link" href="/redaction">{language === 'en' ? 'Editorial workspace' : language === 'ht' ? 'Espas redaksyon' : 'Espace rédaction'} <span aria-hidden="true">↗</span></Link> : null}
          <Link href={accountHref('profil', language)}>{language === 'en' ? 'My profile' : language === 'ht' ? 'Pwofil mwen' : 'Mon profil'}</Link>
          <Link href={accountHref('parametres', language)}>{language === 'en' ? 'Account settings' : language === 'ht' ? 'Paramèt kont' : 'Paramètres du compte'}</Link>
          <form action={logout.bind(null, language)}><button type="submit">{language === 'en' ? 'Sign out' : language === 'ht' ? 'Dekonekte' : 'Déconnexion'}</button></form>
        </div>
      </details> : <Link className="site-nav__account" href="/compte/connexion">
        {language === 'en' ? 'Sign in' : language === 'ht' ? 'Konekte' : 'Connexion'}
      </Link>}
      <span className="site-nav__divider" aria-hidden="true" />
      <details className="site-nav__language-menu" key={`language-${pathname}`}>
        <summary aria-label={language === 'en' ? 'Choose language' : language === 'ht' ? 'Chwazi lang' : 'Choisir la langue'}><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3 4 6 4 9s-1 6-4 9M12 3c-3 3-4 6-4 9s1 6 4 9"/></svg><span>{language.toUpperCase()}</span></summary>
        <div className="site-nav__language-options">
        {languages.map((option) => (
          <Link
            key={option}
            href={languageHref(option)}
            hrefLang={option}
            lang={option}
            aria-current={option === language ? 'true' : undefined}
            className={option === language ? 'is-active' : undefined}
          >
            {option === 'fr' ? 'Français' : option === 'ht' ? 'Kreyòl ayisyen' : 'English'}
          </Link>
        ))}
        </div>
      </details>
    </nav>
  </>)
}
