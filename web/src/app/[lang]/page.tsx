import type { Metadata } from 'next'
import Image from 'next/image'
import Link from 'next/link'
import { notFound } from 'next/navigation'

import { NewsletterSignup } from '@/components/newsletter-signup'
import { demoArticles } from '@/lib/demo-articles'
import { copy, formatDate, isLanguage, type Language } from '@/lib/locale'
import { getPublication, listPublications, type PublicationSummary, type PublicMedia } from '@/lib/publications'

export const dynamic = 'force-dynamic'

type Props = { params: Promise<{ lang: string }>; searchParams: Promise<{ page?: string; newsletter?: string | string[]; preview?: string }> }
type Story = PublicationSummary & { cover: PublicMedia | null }

const labels: Record<Language, { hero: string; latest: string; featured: string; more: string; read: string; all: string }> = {
  fr: { hero: 'À la une', latest: 'En ce moment', featured: 'Notre sélection', more: 'À découvrir', read: 'Lire l’article', all: 'Voir les autres articles' },
  ht: { hero: 'Nouvèl prensipal', latest: 'Sa k ap pase', featured: 'Seleksyon nou', more: 'Pou dekouvri', read: 'Li atik la', all: 'Gade lòt atik yo' },
  en: { hero: 'Top story', latest: 'In the news', featured: 'Our selection', more: 'Explore more', read: 'Read the article', all: 'See more articles' },
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { lang } = await params
  return isLanguage(lang) ? { title: copy[lang].home } : {}
}

function href(story: Story): string { return `/${story.language}/articles/${encodeURIComponent(story.slug)}${story.id.startsWith('demo-') ? '?preview=1' : ''}` }
function safeImage(story: Story): PublicMedia | null {
  return story.cover && (/^\/api\/v1\/media\/[0-9a-f-]+\/content$/.test(story.cover.url) || (story.id.startsWith('demo-') && /^\/demo\/(mache|jen|kot)\.png$/.test(story.cover.url))) ? story.cover : null
}
function StoryImage({ story, priority = false }: { story: Story; priority?: boolean }) {
  const media = safeImage(story)
  return media ? <Image src={media.url} alt={media.alt_text} fill sizes="(max-width: 700px) 100vw, (max-width: 1100px) 50vw, 70vw" priority={priority} unoptimized /> : <span className="story-image-fallback" aria-hidden="true"><span>S<span>•</span>P</span></span>
}
function StoryDate({ story, language }: { story: Story; language: Language }) {
  return <time dateTime={story.published_at}>{formatDate(story.published_at, language)}</time>
}

export default async function HomePage({ params, searchParams }: Props) {
  const { lang } = await params
  if (!isLanguage(lang)) notFound()
  const { page: rawPage, newsletter, preview } = await searchParams
  const parsedPage = Number(rawPage ?? 1)
  const page = Number.isSafeInteger(parsedPage) && parsedPage >= 1 && parsedPage <= 10000 ? parsedPage : 1
  const requestedPreview = process.env.NODE_ENV === 'development' && preview === '1'
  const liveSummaries = requestedPreview ? [] : await listPublications(lang, (page - 1) * 10)
  const isPreview = process.env.NODE_ENV === 'development' && (requestedPreview || (page === 1 && preview !== '0' && liveSummaries.length === 0))
  const demoStories = isPreview ? demoArticles(lang) : []
  const summaries = isPreview ? demoStories : liveSummaries
  const stories: Story[] = isPreview ? demoStories.map((article) => ({ ...article, cover: article.media[0] ?? null })) : await Promise.all(summaries.slice(0, 10).map(async (summary) => {
    const detail = await getPublication(lang, summary.slug).catch(() => null)
    return { ...summary, cover: detail?.media.find((item) => item.is_cover) ?? detail?.media[0] ?? null }
  }))
  const [lead, ...rest] = stories
  const teasers = rest.slice(0, 2)
  const trend = rest.slice(2, 6)
  const featured = rest.slice(6, 10)
  const text = labels[lang]

  return <main className="magazine-home">
    {isPreview ? <div className="demo-banner" role="note">{lang === 'ht' ? 'APÈSI DEVLOPMAN · ATIK AK FOTO FIKTIF' : lang === 'fr' ? 'APERÇU DE DÉVELOPPEMENT · ARTICLES ET PHOTOS FICTIFS' : 'DEVELOPMENT PREVIEW · FICTIONAL ARTICLES AND PHOTOS'}</div> : null}
    {lead ? <>
      <section className="magazine-hero" aria-label={text.hero}>
        <div className="magazine-hero__visual"><StoryImage story={lead} priority /><div className="magazine-hero__shade" /></div>
        <div className="magazine-hero__inner">
          <div className="magazine-hero__copy"><span className="story-tag">{text.hero}</span><StoryDate story={lead} language={lang} /><h1><Link href={href(lead)}>{lead.title}</Link></h1><p>{lead.excerpt}</p><Link href={href(lead)} className="hero-read">{text.read} <span aria-hidden="true">↗</span></Link></div>
          {teasers.length ? <div className="hero-teasers">{teasers.map((story) => <Link className="hero-teaser" href={href(story)} key={story.id}><span className="hero-teaser__image"><StoryImage story={story} /></span><span><StoryDate story={story} language={lang} /><strong>{story.title}</strong></span></Link>)}</div> : null}
        </div>
      </section>
      <div className="magazine-shell">
        {trend.length ? <section className="magazine-section" id="latest" aria-labelledby="latest-heading"><div className="section-heading"><h2 id="latest-heading">{text.latest}</h2><span /></div><div className="news-grid">
          {trend[0] ? <Link href={href(trend[0])} className="news-lead"><StoryImage story={trend[0]} /><span className="news-lead__shade" /><span className="news-lead__copy"><StoryDate story={trend[0]} language={lang} /><strong>{trend[0].title}</strong></span></Link> : null}
          <div className="news-list">{trend.slice(1).map((story) => <Link href={href(story)} className="news-list__row" key={story.id}><span className="news-list__image"><StoryImage story={story} /></span><span><StoryDate story={story} language={lang} /><strong>{story.title}</strong></span></Link>)}</div>
          <aside className="news-aside"><h3>{text.more}</h3><p>{lead.excerpt}</p><Link href={href(lead)}>{text.read} <span aria-hidden="true">↗</span></Link></aside>
        </div></section> : null}
        {featured.length ? <section className="magazine-section magazine-section--featured" id="featured" aria-labelledby="featured-heading"><div className="section-heading"><h2 id="featured-heading">{text.featured}</h2><span /></div><div className="feature-grid">{featured.map((story, index) => <Link href={href(story)} className={index === 0 ? 'feature-card feature-card--large' : 'feature-card'} key={story.id}><span className="feature-card__image"><StoryImage story={story} /></span><span className="feature-card__body"><StoryDate story={story} language={lang} /><strong>{story.title}</strong><span>{story.excerpt}</span></span></Link>)}</div></section> : null}
        {page > 1 || summaries.length > 10 ? <nav className="pagination" aria-label="Pagination">{page > 1 ? <Link href={`/${lang}?page=${page - 1}`}>← {copy[lang].previous}</Link> : <span />}{summaries.length > 10 ? <Link href={`/${lang}?page=${page + 1}`}>{text.all} →</Link> : null}</nav> : null}
        <NewsletterSignup language={lang} status={newsletter} demo={isPreview} />
      </div>
    </> : <div className="magazine-shell"><section className="empty-state"><h1>{copy[lang].noArticles}</h1><p>{copy[lang].noArticlesDescription}</p></section><NewsletterSignup language={lang} status={newsletter} /></div>}
  </main>
}
