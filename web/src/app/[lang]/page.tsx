import type { Metadata } from 'next'
import Link from 'next/link'
import { notFound } from 'next/navigation'

import { copy, formatDate, isLanguage, type Language } from '@/lib/locale'
import { listPublications, type PublicationSummary } from '@/lib/publications'
import { NewsletterSignup } from '@/components/newsletter-signup'

export const dynamic = 'force-dynamic'

type Props = {
  params: Promise<{ lang: string }>
  searchParams: Promise<{ page?: string; newsletter?: string | string[] }>
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { lang } = await params
  if (!isLanguage(lang)) return {}
  return { title: copy[lang].home }
}

function articleHref(article: PublicationSummary): string {
  return `/${article.language}/articles/${encodeURIComponent(article.slug)}`
}

function DateLabel({ article, language }: { article: PublicationSummary; language: Language }) {
  return <time dateTime={article.published_at}>{formatDate(article.published_at, language)}</time>
}

export default async function HomePage({ params, searchParams }: Props) {
  const { lang } = await params
  if (!isLanguage(lang)) notFound()
  const { page: rawPage, newsletter } = await searchParams
  const parsedPage = Number(rawPage ?? 1)
  const page = Number.isSafeInteger(parsedPage) && parsedPage >= 1 && parsedPage <= 10000 ? parsedPage : 1
  const offset = (page - 1) * 10
  const articles = await listPublications(lang, offset)
  const visible = articles.slice(0, 10)
  const [lead, ...rest] = visible
  const recent = rest.slice(0, 4)
  const other = rest.slice(4)
  const labels = copy[lang]

  return (
    <main className="page-shell">
      {lead ? (
        <>
          <section className="lead-grid" aria-label={labels.recent}>
            <article className="lead-story">
              <DateLabel article={lead} language={lang} />
              <h1><Link href={articleHref(lead)}>{lead.title}</Link></h1>
              <p>{lead.excerpt}</p>
              <Link className="text-link lead-story__link" href={articleHref(lead)}>{labels.read} <span aria-hidden="true">→</span></Link>
            </article>
            <div className="recent-stories">
              <h2>{labels.recent}</h2>
              <ol>
                {recent.map((article) => (
                  <li key={article.id}>
                    <DateLabel article={article} language={lang} />
                    <h3><Link href={articleHref(article)}>{article.title}</Link></h3>
                  </li>
                ))}
              </ol>
            </div>
          </section>
          {other.length > 0 ? (
            <section className="other-stories" aria-labelledby="other-stories-heading">
              <h2 id="other-stories-heading">{labels.more}</h2>
              <ol>
                {other.map((article) => (
                  <li key={article.id}>
                    <DateLabel article={article} language={lang} />
                    <h3><Link href={articleHref(article)}>{article.title}</Link></h3>
                    <Link className="text-link" href={articleHref(article)}>{labels.read} <span aria-hidden="true">→</span></Link>
                  </li>
                ))}
              </ol>
            </section>
          ) : null}
        </>
      ) : (
        <section className="empty-state">
          <h1>{labels.noArticles}</h1>
          <p>{labels.noArticlesDescription}</p>
        </section>
      )}
      {page > 1 || articles.length > 10 ? (
        <nav className="pagination" aria-label="Pagination">
          {page > 1 ? <Link href={`/${lang}?page=${page - 1}`}>← {labels.previous}</Link> : <span />}
          {articles.length > 10 ? <Link href={`/${lang}?page=${page + 1}`}>{labels.next} →</Link> : null}
        </nav>
      ) : null}
      <NewsletterSignup language={lang} status={newsletter} />
    </main>
  )
}
