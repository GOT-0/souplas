import Image from 'next/image'
import Link from 'next/link'
import { PageViewTracker } from './analytics-tracker'
import { publicApiOrigin } from '@/lib/advertising'

import { copy, formatDate, type Language } from '@/lib/locale'
import { getCountries, getDepartments, searchPublications, type PublicMedia } from '@/lib/publications'
import { rubrics, taxonomyLabel, type EditorialRubric, type GeographicScope } from '@/lib/taxonomy'

const pageSize = 12

const labels: Record<
  Language,
  {
    search: string
    searchPlaceholder: string
    rubric: string
    allRubrics: string
    submit: string
    result: (count: number) => string
    empty: string
    noMatch: string
    author: string
    uncategorized: string
    previous: string
    next: string
  }
> = {
  fr: {
    search: 'Rechercher des articles',
    searchPlaceholder: 'Titre, contenu, auteur, mot-clé…',
    rubric: 'Rubrique',
    allRubrics: 'Toutes les rubriques',
    submit: 'Rechercher',
    result: (count) => `${count} résultat${count > 1 ? 's' : ''}`,
    empty: 'Aucun article publié dans cette rubrique pour le moment.',
    noMatch: 'Aucun article ne correspond à votre recherche.',
    author: 'Par',
    uncategorized: 'Sans rubrique',
    previous: 'Précédent',
    next: 'Suivant',
  },
  ht: {
    search: 'Chèche atik',
    searchPlaceholder: 'Tit, tèks, otè, mo kle…',
    rubric: 'Rubrik',
    allRubrics: 'Tout rubrik yo',
    submit: 'Chèche',
    result: (count) => `${count} rezilta`,
    empty: 'Pa gen atik ki pibliye nan rubrik sa a pou kounye a.',
    noMatch: 'Pa gen atik ki koresponn ak rechèch ou a.',
    author: 'Pa',
    uncategorized: 'San rubrik',
    previous: 'Anvan',
    next: 'Apre',
  },
  en: {
    search: 'Search articles',
    searchPlaceholder: 'Title, content, author, keyword…',
    rubric: 'Section',
    allRubrics: 'All sections',
    submit: 'Search',
    result: (count) => `${count} result${count === 1 ? '' : 's'}`,
    empty: 'No articles have been published in this section yet.',
    noMatch: 'No articles match your search.',
    author: 'By',
    uncategorized: 'Uncategorized',
    previous: 'Previous',
    next: 'Next',
  },
}

function safeCover(media: PublicMedia | null): PublicMedia | null {
  return media && /^\/api\/v1\/media\/[0-9a-f-]+\/content$/.test(media.url) ? media : null
}

export async function PublicationListing({
  language,
  title,
  intro,
  query,
  page,
  rubric,
  geographicScope,
  departmentCode,
  countryCode,
  continent,
  publishedFrom,
  publishedTo,
  path,
}: {
  language: Language
  title: string
  intro: string
  query: string
  page: number
  rubric?: EditorialRubric
  geographicScope?: GeographicScope
  departmentCode?: string
  countryCode?: string
  continent?: string
  publishedFrom?: string
  publishedTo?: string
  path?: string
}) {
  const [result, countries, departments] = await Promise.all([searchPublications(language, (page - 1) * pageSize, {
    query: query || undefined,
    rubric,
    geographic_scope: geographicScope,
    department_code: departmentCode,
    country_code: countryCode,
    continent,
    published_from: publishedFrom,
    published_to: publishedTo,
    limit: pageSize,
  }), getCountries(), getDepartments()])
  const text = labels[language]
  const countryNames = new Intl.DisplayNames([language === 'ht' ? 'fr' : language], { type: 'region' })
  const baseHref = path ?? `/${language}/articles`
  const pageHref = (nextPage: number) => {
    const params = new URLSearchParams()
    if (query) params.set('q', query)
    if (rubric && !baseHref.includes('/rubriques/')) params.set('rubric', rubric)
    for (const [key, value] of Object.entries({ geographic_scope: geographicScope, department_code: departmentCode, country_code: countryCode, continent, published_from: publishedFrom, published_to: publishedTo })) if (value) params.set(key, value)
    if (nextPage > 1) params.set('page', String(nextPage))
    const suffix = params.toString()
    return suffix ? `${baseHref}?${suffix}` : baseHref
  }
  const pageCount = Math.ceil(result.total / pageSize)

  return (
    <main className="publication-listing">
      <PageViewTracker pageType={path?.includes('/rubriques/') ? 'rubric' : path?.includes('/actualites/') ? 'scope' : 'articles'} pageKey={path?.includes('/rubriques/') ? rubric ?? 'articles' : path?.includes('/actualites/') ? geographicScope ?? 'articles' : 'articles'} language={language} apiOrigin={publicApiOrigin()} />
      <header className="publication-listing__header">
        <p className="publication-listing__eyebrow">SouPlas</p>
        <h1>{title}</h1>
        <p>{intro}</p>
      </header>
      <form className="publication-filters" action={baseHref} method="get" role="search">
        <label>
          <span>{text.search}</span>
          <input
            type="search"
            name="q"
            defaultValue={query}
            maxLength={120}
            placeholder={text.searchPlaceholder}
          />
        </label>
        {rubric && baseHref.includes('/rubriques/') ? (
          <input type="hidden" name="rubric" value={rubric} />
        ) : (
          <label>
            <span>{text.rubric}</span>
            <select name="rubric" defaultValue={rubric ?? ''}>
              <option value="">{text.allRubrics}</option>
              {rubrics.map((option) => (
                <option key={option} value={option}>
                  {taxonomyLabel(language, option)}
                </option>
              ))}
            </select>
          </label>
        )}
        {path && geographicScope ? <input type="hidden" name="geographic_scope" value={geographicScope} /> : <label><span>{language === 'en' ? 'Area' : language === 'ht' ? 'Zòn' : 'Périmètre'}</span><select name="geographic_scope" defaultValue={geographicScope ?? ''}><option value="">{language === 'en' ? 'All areas' : language === 'ht' ? 'Tout zòn' : 'Tous les périmètres'}</option><option value="regional">{language === 'en' ? 'Regional' : language === 'ht' ? 'Rejyonal' : 'Régional'}</option><option value="national">{language === 'en' ? 'National' : language === 'ht' ? 'Nasyonal' : 'National'}</option><option value="international">International</option></select></label>}
        <label><span>{language === 'en' ? 'Department' : language === 'ht' ? 'Depatman' : 'Département'}</span><select name="department_code" defaultValue={departmentCode ?? ''}><option value="">{language === 'en' ? 'All departments' : language === 'ht' ? 'Tout depatman' : 'Tous les départements'}</option>{departments.map(item => <option key={item.code} value={item.code}>{item.name}</option>)}</select></label>
        <label><span>{language === 'en' ? 'Country' : language === 'ht' ? 'Peyi' : 'Pays'}</span><select name="country_code" defaultValue={countryCode ?? ''}><option value="">{language === 'en' ? 'All countries' : language === 'ht' ? 'Tout peyi' : 'Tous les pays'}</option>{countries.map(item => <option key={item.code} value={item.code}>{countryNames.of(item.code) ?? item.name}</option>)}</select></label>
        <label><span>Continent</span><select name="continent" defaultValue={continent ?? ''}><option value="">{language === 'en' ? 'All continents' : language === 'ht' ? 'Tout kontinan' : 'Tous les continents'}</option>{['Africa', 'America', 'Antarctica', 'Asia', 'Europe', 'Oceania'].map(item => <option key={item} value={item}>{item}</option>)}</select></label>
        <label><span>{language === 'en' ? 'From' : language === 'ht' ? 'Depi' : 'Depuis le'}</span><input name="published_from" type="date" defaultValue={publishedFrom ?? ''} /></label>
        <label><span>{language === 'en' ? 'To' : language === 'ht' ? 'Jiska' : 'Jusqu’au'}</span><input name="published_to" type="date" defaultValue={publishedTo ?? ''} /></label>
        <button type="submit">{text.submit}</button>
      </form>

      <section className="publication-results" aria-live="polite">
        <p className="publication-results__count" role="status">
          {text.result(result.total)}
        </p>
        {result.items.length === 0 ? (
          <p className="publication-results__empty">
            {query ? text.noMatch : rubric ? text.empty : copy[language].noArticles}
          </p>
        ) : (
          <div className="publication-card-grid">
            {result.items.map((article) => {
              const cover = safeCover(article.cover_media)
              const associatedRubric = rubric ?? article.category ?? article.topics?.[0]
              const href = `/${language}/articles/${encodeURIComponent(article.slug)}`
              return (
                <article className="publication-card" key={article.id}>
                  <Link className="publication-card__link" href={href}>
                    <span className="publication-card__image">
                      {cover ? (
                        <Image
                          src={cover.url}
                          alt={cover.alt_text}
                          fill
                          sizes="(max-width: 700px) 100vw, (max-width: 1000px) 50vw, 33vw"
                          unoptimized
                        />
                      ) : (
                        <span className="publication-card__image-fallback" aria-hidden="true">
                          S<span>•</span>P
                        </span>
                      )}
                    </span>
                    <span className="publication-card__content">
                      <span className="publication-card__rubric">
                        {associatedRubric
                          ? taxonomyLabel(language, associatedRubric)
                          : text.uncategorized}
                      </span>
                      <strong>{article.title}</strong>
                      <span className="publication-card__excerpt">{article.excerpt}</span>
                      <span className="publication-card__meta">
                        {article.author_display_name
                          ? `${text.author} ${article.author_display_name}`
                          : null}
                        {article.author_display_name ? <span aria-hidden="true">·</span> : null}
                        <time dateTime={article.published_at}>
                          {formatDate(article.published_at, language)}
                        </time>
                      </span>
                    </span>
                  </Link>
                </article>
              )
            })}
          </div>
        )}
        {pageCount > 1 ? (
          <nav className="publication-pagination" aria-label="Pagination">
            {page > 1 ? (
              <Link href={pageHref(page - 1)}>← {text.previous}</Link>
            ) : (
              <span />
            )}
            <span>
              {page} / {pageCount}
            </span>
            {page < pageCount ? (
              <Link href={pageHref(page + 1)}>{text.next} →</Link>
            ) : (
              <span />
            )}
          </nav>
        ) : null}
      </section>
    </main>
  )
}
