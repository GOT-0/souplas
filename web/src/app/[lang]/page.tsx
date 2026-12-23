import type { Metadata } from 'next'
import Image from 'next/image'
import Link from 'next/link'
import { notFound } from 'next/navigation'

import { NewsletterSignup } from '@/components/newsletter-signup'
import { AdvertisementPlacement } from '@/components/advertisement'
import { PageViewTracker } from '@/components/analytics-tracker'
import { getPlacements, publicApiOrigin } from '@/lib/advertising'
import { copy, formatDate, isLanguage, type Language } from '@/lib/locale'
import { getPublication, homepagePublications, listPublications, type PublicationSummary, type PublicMedia, type PublicPublicationCard } from '@/lib/publications'
import { taxonomyLabel } from '@/lib/taxonomy'

export const dynamic = 'force-dynamic'

type Props = { params: Promise<{ lang: string }>; searchParams: Promise<{ page?: string; newsletter?: string | string[] }> }
type Story = PublicationSummary & { cover: PublicMedia | null }

const labels: Record<Language, { hero: string; latest: string; featured: string; more: string; read: string; all: string }> = {
  fr: { hero: 'À la une', latest: 'Dernières actualités', featured: 'Notre sélection', more: 'À découvrir', read: 'Lire l’article', all: 'Voir les autres articles' },
  ht: { hero: 'Nouvèl prensipal', latest: 'Dènye nouvèl', featured: 'Seleksyon nou', more: 'Pou dekouvri', read: 'Li atik la', all: 'Gade lòt atik yo' },
  en: { hero: 'Top story', latest: 'Latest news', featured: 'Our selection', more: 'Explore more', read: 'Read the article', all: 'See more articles' },
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { lang } = await params
  return isLanguage(lang) ? { title: copy[lang].home } : {}
}

function href(story: Story): string { return `/${story.language}/articles/${encodeURIComponent(story.slug)}` }
function safeImage(story: Story): PublicMedia | null {
  return story.cover && /^\/api\/v1\/media\/[0-9a-f-]+\/content$/.test(story.cover.url) ? story.cover : null
}
function StoryImage({ story, priority = false }: { story: Story; priority?: boolean }) {
  const media = safeImage(story)
  return media ? <Image src={media.url} alt={media.alt_text} fill sizes="(max-width: 700px) 100vw, (max-width: 1100px) 50vw, 70vw" priority={priority} unoptimized /> : <span className="story-image-fallback" aria-hidden="true"><span>S<span>•</span>P</span></span>
}
function StoryDate({ story, language }: { story: Story; language: Language }) {
  return <span className="story-meta">{story.category ? <span>{taxonomyLabel(language, story.category)}</span> : null}<time dateTime={story.published_at}>{formatDate(story.published_at, language)}</time></span>
}

export default async function HomePage({ params, searchParams }: Props) {
  const { lang } = await params
  if (!isLanguage(lang)) notFound()
  const { page: rawPage, newsletter } = await searchParams
  const parsedPage = Number(rawPage ?? 1)
  const page = Number.isSafeInteger(parsedPage) && parsedPage >= 1 && parsedPage <= 10000 ? parsedPage : 1
  const adsPromise = getPlacements('homepage', lang)
  let liveSummaries: PublicationSummary[] = []
  let homepageCards: PublicPublicationCard[] | null = null
  let apiUnavailable = false
  try { [liveSummaries, homepageCards] = await Promise.all([listPublications(lang, (page - 1) * 10), homepagePublications(lang).catch(error => { console.error('Homepage selection unavailable', error); return null })]) }
  catch { apiUnavailable = true }
  if (apiUnavailable) return <main className="page-shell empty-state" role="alert"><h1>{copy[lang].unavailable}</h1><p>{copy[lang].unavailableDescription}</p><Link className="text-link" href={`/${lang}`}>{copy[lang].retry} →</Link></main>
  const summaries = liveSummaries
  const stories: Story[] = await Promise.all(summaries.slice(0, 10).map(async (summary) => {
    const detail = await getPublication(lang, summary.slug).catch(() => null)
    return { ...summary, cover: detail?.media.find((item) => item.is_cover) ?? detail?.media[0] ?? null }
  }))
  const heroStories: Story[] = homepageCards ? homepageCards.map(item => ({ ...item, cover: item.cover_media })) : stories.slice(0, 3)
  const [lead, ...teasers] = heroStories
  const heroIds = new Set(heroStories.map(item => item.id))
  const rest = stories.filter(item => !heroIds.has(item.id))
  const scopeSummaries = await Promise.all((['regional', 'national', 'international'] as const).map(scope => listPublications(lang, 0, { geographic_scope: scope }).catch(() => [])))
  const scopeLabels = {
    fr: ['Actualité régionale', 'Actualité nationale', 'Actualité internationale'],
    ht: ['Nouvèl rejyonal', 'Nouvèl nasyonal', 'Nouvèl entènasyonal'],
    en: ['Regional news', 'National news', 'International news'],
  }[lang]
  const trend = rest.slice(0, 4)
  const featured = rest.slice(4, 10)
  const text = labels[lang]
  const advertisements = await adsPromise

  return <main className="magazine-home"><PageViewTracker pageType="home" pageKey="home" language={lang} apiOrigin={publicApiOrigin()} />
    {lead ? <>
      <section className="magazine-hero" aria-label={text.hero}>
        <div className="magazine-hero__visual"><StoryImage story={lead} priority /><div className="magazine-hero__shade" /></div>
        <div className="magazine-hero__inner">
          <div className="magazine-hero__copy"><span className="story-tag">{text.hero}</span><StoryDate story={lead} language={lang} /><h1><Link href={href(lead)}>{lead.title}</Link></h1><p>{lead.excerpt}</p><Link href={href(lead)} className="hero-read">{text.read} <span aria-hidden="true">↗</span></Link></div>
          {teasers.length ? <div className="hero-teasers">{teasers.map((story) => <Link className="hero-teaser" href={href(story)} key={story.id}><span className="hero-teaser__image"><StoryImage story={story} /></span><span><StoryDate story={story} language={lang} /><strong>{story.title}</strong></span></Link>)}</div> : null}
        </div>
      </section>
      <div className="magazine-shell">
        {trend.length ? <section className="magazine-section" id="latest" aria-labelledby="latest-heading"><div className="section-heading"><h2 id="latest-heading">{text.latest}</h2><Link href={`/${lang}/articles`}>{lang === 'en' ? 'View all' : lang === 'ht' ? 'Gade tout' : 'Tout voir'} →</Link></div><div className="news-grid">
          {trend[0] ? <Link href={href(trend[0])} className="news-lead"><StoryImage story={trend[0]} /><span className="news-lead__shade" /><span className="news-lead__copy"><StoryDate story={trend[0]} language={lang} /><strong>{trend[0].title}</strong></span></Link> : null}
          <div className="news-list">{trend.slice(1).map((story) => <Link href={href(story)} className="news-list__row" key={story.id}><span className="news-list__image"><StoryImage story={story} /></span><span><StoryDate story={story} language={lang} /><strong>{story.title}</strong></span></Link>)}</div>
          <aside className="news-aside"><h3>{text.more}</h3><p>{lead.excerpt}</p><Link href={href(lead)}>{text.read} <span aria-hidden="true">↗</span></Link></aside>
        </div></section> : null}
        {featured.length ? <section className="magazine-section magazine-section--featured" id="featured" aria-labelledby="featured-heading"><div className="section-heading"><h2 id="featured-heading">{text.featured}</h2><span /></div><div className="feature-grid">{featured.map((story, index) => <Link href={href(story)} className={index === 0 ? 'feature-card feature-card--large' : 'feature-card'} key={story.id}><span className="feature-card__image"><StoryImage story={story} /></span><span className="feature-card__body"><StoryDate story={story} language={lang} /><strong>{story.title}</strong><span>{story.excerpt}</span></span></Link>)}</div></section> : null}
        {(['regional', 'national', 'international'] as const).map((scope, index) => <section className="magazine-section" key={scope} aria-labelledby={`scope-${scope}`}><div className="section-heading"><h2 id={`scope-${scope}`}>{scopeLabels[index]}</h2><Link href={`/${lang}/actualites/${scope}`}>{lang === 'en' ? 'View all' : lang === 'ht' ? 'Gade tout' : 'Tout voir'} →</Link></div>{scopeSummaries[index].length ? <div className="feature-grid">{scopeSummaries[index].slice(0, 3).map(summary => { const story: Story = { ...summary, cover: stories.find(item => item.id === summary.id)?.cover ?? null }; return <Link href={href(story)} className="feature-card" key={story.id}><span className="feature-card__image"><StoryImage story={story} /></span><span className="feature-card__body"><StoryDate story={story} language={lang} /><strong>{story.title}</strong><span>{story.excerpt}</span></span></Link> })}</div> : <p>{copy[lang].noArticles}</p>}</section>)}
        {page > 1 || summaries.length > 10 ? <nav className="pagination" aria-label="Pagination">{page > 1 ? <Link href={`/${lang}?page=${page - 1}`}>← {copy[lang].previous}</Link> : <span />}{summaries.length > 10 ? <Link href={`/${lang}?page=${page + 1}`}>{text.all} →</Link> : null}</nav> : null}
        <AdvertisementPlacement advertisements={advertisements} apiOrigin={publicApiOrigin()} title={lang === 'ht' ? 'Piblisite' : lang === 'en' ? 'Advertisement' : 'Publicité'} />
        <NewsletterSignup language={lang} status={newsletter} />
      </div>
    </> : <div className="magazine-shell"><section className="empty-state"><h1>{copy[lang].noArticles}</h1><p>{copy[lang].noArticlesDescription}</p></section><AdvertisementPlacement advertisements={advertisements} apiOrigin={publicApiOrigin()} title={lang === 'ht' ? 'Piblisite' : lang === 'en' ? 'Advertisement' : 'Publicité'} /><NewsletterSignup language={lang} status={newsletter} /></div>}
  </main>
}
