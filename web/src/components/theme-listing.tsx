import Link from 'next/link'
import { PageViewTracker } from './analytics-tracker'
import { publicApiOrigin } from '@/lib/advertising'

import { copy, formatDate, type Language } from '@/lib/locale'
import { listPublications } from '@/lib/publications'
import { sectionFilter, taxonomyLabel, themeHref, themeSections, type Theme } from '@/lib/taxonomy'

const pageSize = 10

const text: Record<Language, { sections: string; latest: string; count: string; empty: string; intro: string }> = {
  fr: { sections: 'Explorer les rubriques', latest: 'Articles récents', count: 'Parcourir', empty: 'Aucun article dans cette rubrique pour le moment.', intro: 'Retrouvez les articles publiés dans cette thématique.' },
  ht: { sections: 'Dekouvri rubrik yo', latest: 'Atik resan', count: 'Gade', empty: 'Pa gen atik nan rubrik sa a pou kounye a.', intro: 'Li atik ki pibliye sou tèm sa a.' },
  en: { sections: 'Explore sections', latest: 'Recent articles', count: 'Browse', empty: 'No articles in this section yet.', intro: 'Read the articles published on this theme.' },
}

export async function ThemeListing({ language, theme, section, page }: { language: Language; theme: Theme; section?: string; page: number }) {
  let articles: Awaited<ReturnType<typeof listPublications>> = []
  let unavailable = false
  try { articles = await listPublications(language, (page - 1) * pageSize, sectionFilter(theme, section)) }
  catch { unavailable = true }
  const visible = articles.slice(0, pageSize)
  const base = themeHref(language, theme, section)
  const title = section ? taxonomyLabel(language, section) : taxonomyLabel(language, theme)
  const labels = text[language]

  return <main className="theme-page">
    {!unavailable && <PageViewTracker pageType={section ? 'theme_section' : 'theme'} pageKey={section ? `${theme}/${section}` : theme} language={language} apiOrigin={publicApiOrigin()} />}
    <div className="theme-page__eyebrow"><Link href={`/${language}`}>{copy[language].home}</Link><span aria-hidden="true">/</span>{section ? <><Link href={themeHref(language, theme)}>{taxonomyLabel(language, theme)}</Link><span aria-hidden="true">/</span></> : null}<span>{title}</span></div>
    <header className="theme-page__header"><span className="theme-page__kicker">SouPlas · {taxonomyLabel(language, theme)}</span><h1>{title}</h1><p>{labels.intro}</p></header>
    <nav className={themeSections[theme].length === 6 ? 'theme-sections theme-sections--six' : 'theme-sections'} aria-label={labels.sections}>
      {themeSections[theme].map(item => <Link key={item} href={themeHref(language, theme, item)} aria-current={section === item ? 'page' : undefined}><span>{taxonomyLabel(language, item)}</span><span aria-hidden="true">↗</span></Link>)}
    </nav>
    <section className="theme-articles" aria-labelledby="theme-articles-heading"><div className="section-heading"><h2 id="theme-articles-heading">{labels.latest}</h2><span /></div>
      {unavailable ? <p className="theme-page__empty" role="alert">{copy[language].unavailableDescription} <Link className="text-link" href={base}>{copy[language].retry} →</Link></p> : visible.length ? <div className="theme-articles__grid">{visible.map(article => <article className="theme-story" key={article.id}>
        <span className="theme-story__category">{article.category ? taxonomyLabel(language, article.category) : taxonomyLabel(language, theme)}</span>
        <time dateTime={article.published_at}>{formatDate(article.published_at, language)}</time>
        <h3><Link href={`/${language}/articles/${encodeURIComponent(article.slug)}`}>{article.title}</Link></h3>
        <p>{article.excerpt}</p><Link className="theme-story__read" href={`/${language}/articles/${encodeURIComponent(article.slug)}`}>{copy[language].read} →</Link>
      </article>)}</div> : <p className="theme-page__empty">{labels.empty}</p>}
      {page > 1 || articles.length > pageSize ? <nav className="pagination" aria-label="Pagination">{page > 1 ? <Link href={`${base}?page=${page - 1}`}>← {copy[language].previous}</Link> : <span />}{articles.length > pageSize ? <Link href={`${base}?page=${page + 1}`}>{copy[language].next} →</Link> : null}</nav> : null}
    </section>
  </main>
}
