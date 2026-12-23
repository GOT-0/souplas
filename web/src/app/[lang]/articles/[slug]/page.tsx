import { RichText } from '@/components/rich-text'
import { EditorialCommitment } from '@/components/editorial-commitment'
import type { Metadata } from 'next'
import Image from 'next/image'
import Link from 'next/link'
import { notFound } from 'next/navigation'

import { CommentSection } from '@/components/comment-section'
import { ArticleShare } from '@/components/article-share'
import { ArticleLike } from '@/components/article-like'
import { AdvertisementPlacement } from '@/components/advertisement'
import { ArticleViewTracker } from '@/components/analytics-tracker'
import { getPlacements, publicApiOrigin, type PublicAdvertisement } from '@/lib/advertising'
import { copy, formatPublicationDate, isLanguage } from '@/lib/locale'
import { getComments, getLikeCount, getPublication, type Publication, type PublicMedia } from '@/lib/publications'
import { ApiError, api, protectedApi, readGuestToken, readSession, type Me } from '@/lib/private-api'
import { taxonomyLabel } from '@/lib/taxonomy'

export const dynamic = 'force-dynamic'

type Props = { params: Promise<{ lang: string; slug: string }>; searchParams: Promise<{ comment?: string; report?: string; like?: string }> }

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { lang, slug } = await params
  if (!isLanguage(lang)) return {}
  let article: Publication | null
  try { article = await getPublication(lang, slug) }
  catch { return { title: copy[lang].unavailable } }
  if (!article) return { title: copy[lang].notFound }
  return { title: article.title, description: article.excerpt }
}

function MediaFigure({ media, cover = false }: { media: PublicMedia; cover?: boolean }) {
  if (!/^\/api\/v1\/media\/[0-9a-f-]+\/content$/.test(media.url)) return null
  return (
    <figure className={cover ? 'article-media article-media--cover' : 'article-media'}>
      <Image
        src={media.url}
        alt={media.alt_text}
        width={media.width}
        height={media.height}
        sizes="(max-width: 800px) 100vw, 1000px"
        unoptimized
      />
      {media.caption || media.credit ? (
        <figcaption>
          <span>{media.caption}</span>
          {media.credit ? <span>{media.credit}</span> : null}
        </figcaption>
      ) : null}
    </figure>
  )
}

export default async function ArticlePage({ params, searchParams }: Props) {
  const { lang, slug } = await params
  if (!isLanguage(lang)) notFound()
  const { comment: commentStatus, report: reportStatus } = await searchParams
  let article: Publication | null
  try { article = await getPublication(lang, slug) }
  catch { return <main className="page-shell empty-state" role="alert"><h1>{copy[lang].unavailable}</h1><p>{copy[lang].unavailableDescription}</p><Link className="text-link" href={`/${lang}`}>{copy[lang].retry} →</Link></main> }
  if (!article) notFound()
  const adsPromise: Promise<[PublicAdvertisement[], PublicAdvertisement[]]> = Promise.all([getPlacements('article', lang, 2), getPlacements('sidebar', lang, 2)])
  const labels = copy[lang]
  const session = await readSession()
  let me: Me | null = null
  if (session) {
    try { me = await protectedApi<Me>('/auth/me') }
    catch (error) { if (!(error instanceof ApiError && error.status === 401)) throw error }
  }
  const media = [...article.media].sort((a, b) => a.position - b.position)
  const cover = media.find((item) => item.is_cover) ?? (article.body_document ? undefined : media[0])
  const remaining = media.filter((item) => item.media_id !== cover?.media_id)
  const scopeName = article.geographic_scope === 'regional' ? (lang === 'en' ? 'Regional' : lang === 'ht' ? 'Rejyonal' : 'Régional') : article.geographic_scope === 'national' ? (lang === 'en' ? 'National' : lang === 'ht' ? 'Nasyonal' : 'National') : 'International'
  const departmentNames: Record<string, string> = { 'HT-AR': 'Artibonite', 'HT-CE': 'Centre', 'HT-GA': 'Grande-Anse', 'HT-NI': 'Nippes', 'HT-ND': 'Nord', 'HT-NE': 'Nord-Est', 'HT-NO': 'Nord-Ouest', 'HT-OU': 'Ouest', 'HT-SD': 'Sud', 'HT-SE': 'Sud-Est' }
  const countryName = article.country_code ? new Intl.DisplayNames([lang === 'ht' ? 'fr' : lang], { type: 'region' }).of(article.country_code) : null

  let comments: Awaited<ReturnType<typeof getComments>> = []
  let replies: Record<string, Awaited<ReturnType<typeof getComments>>> = {}
  let commentsAvailable = true
  let likesAvailable = true
  let likeCount = 0
  let liked = false
    try {
      comments = await getComments(article.id, lang)
      const rows = await Promise.all(comments.map(async comment => [comment.id, await getComments(article.id, lang, comment.id)] as const))
      replies = Object.fromEntries(rows)
    } catch {
      commentsAvailable = false
    }
    try {
      likeCount = await getLikeCount(article.id, lang)
      if (me?.permissions.includes('publications.like')) {
        liked = (await protectedApi<{ liked: boolean }>(`/community/publications/${article.id}/likes/me?language=${lang}`)).liked
      } else if (!me) {
        const token = await readGuestToken()
        if (token) liked = (await api<{ liked: boolean }>(`/community/guest/publications/${article.id}/likes/me?language=${lang}`, { headers: { 'X-Guest-Token': token } })).liked
      }
    } catch {
      likesAvailable = false
    }
  const [articleAds, sidebarAds] = await adsPromise

  return (
    <main className="article-shell" data-language-paths={JSON.stringify(article.available_languages ?? { [lang]: slug })}>
      <Link className="back-link" href={`/${lang}`}>← {labels.back}</Link>
      <article>
        <header className="article-header">
          <nav className="article-classification" aria-label={lang === 'en' ? 'Article classification' : lang === 'ht' ? 'Klasifikasyon atik' : 'Classement de l’article'}>{article.geographic_scope ? <Link href={`/${lang}/actualites/${article.geographic_scope}`}>{scopeName}</Link> : null}{article.department_code ? <><span aria-hidden="true">/</span><Link href={`/${lang}/articles?geographic_scope=regional&department_code=${article.department_code}`}>{departmentNames[article.department_code] ?? article.department_code}</Link></> : null}{article.geographic_scope === 'international' && article.country_code ? <><span aria-hidden="true">/</span><Link href={`/${lang}/articles?geographic_scope=international&country_code=${article.country_code}`}>{countryName}</Link></> : null}{article.category ? <><span aria-hidden="true">/</span><Link href={article.category === 'vie-locale' || article.category === 'institutions' ? `/${lang}/themes/regions/${article.category}` : `/${lang}/rubriques/${article.category}`}>{taxonomyLabel(lang, article.category)}</Link></> : null}</nav>
          <p className="article-date">{lang === 'en' ? 'Published on' : lang === 'ht' ? 'Pibliye nan dat' : 'Publié le'} <time dateTime={article.published_at}>{formatPublicationDate(article.published_at, lang)}</time></p>
          {article.publication_date_is_estimated && <p className="article-date">{lang === 'en' ? 'The original publication date could not be confirmed.' : lang === 'ht' ? 'Nou pa ka konfime dat premye piblikasyon an.' : 'La date de première publication n’a pas pu être confirmée.'}</p>}
          {article.public_updated_at && <p className="article-date">{lang === 'en' ? 'Updated on' : lang === 'ht' ? 'Mete ajou nan dat' : 'Mis à jour le'} <time dateTime={article.public_updated_at}>{formatPublicationDate(article.public_updated_at, lang)}</time></p>}
          <p className="article-byline">{article.author_display_name ? `${lang === 'en' ? 'By' : lang === 'ht' ? 'Pa' : 'Par'} ${article.author_display_name}` : (lang === 'en' ? 'Editorial byline not recorded' : lang === 'ht' ? 'Siyati editoryal la pa anrejistre' : 'Signature éditoriale non renseignée')}</p>
          <h1>{article.title}</h1>
          <p className="article-deck">{article.excerpt}</p>
          {article.locality && <p className="article-locality">{article.locality}</p>}
        </header>
        <ArticleViewTracker id={article.id} language={lang} apiOrigin={publicApiOrigin()} />
        {cover ? <MediaFigure media={cover} cover /> : null}
        <div className="article-body">
          <RichText document={article.body_document} text={article.body} media={article.media} />
          {!article.body_document && remaining.map((item) => <MediaFigure key={item.media_id} media={item} />)}
        </div>
        {article.public_references?.trim() && <section className="article-references"><h2>{lang === 'en' ? 'Sources and credits' : lang === 'ht' ? 'Sous ak kredi' : 'Sources et crédits'}</h2><RichText document={article.references_document} text={article.public_references} /></section>}
        <EditorialCommitment language={lang} slug={slug} />
      </article>
      <section className="article-actions" id="article-actions" aria-label={lang === 'ht' ? 'Patisipasyon ak pataj' : lang === 'en' ? 'Reactions and sharing' : 'Réactions et partage'}>
        {likesAvailable ? <ArticleLike language={lang} publicationId={article.id} initialCount={likeCount} initialLiked={liked} /> : <span>{lang === 'en' ? 'Likes are temporarily unavailable.' : lang === 'ht' ? 'Mansyon renmen yo pa disponib kounye a.' : 'Les mentions J’aime sont momentanément indisponibles.'}</span>}
        <ArticleShare language={lang} slug={slug} />
      </section>
      <CommentSection language={lang} slug={slug} publicationId={article.id} me={me} comments={comments} replies={replies} available={commentsAvailable} commentStatus={commentStatus} reportStatus={reportStatus} />
      <AdvertisementPlacement advertisements={articleAds} apiOrigin={publicApiOrigin()} title={lang === 'ht' ? 'Piblisite' : lang === 'en' ? 'Advertisement' : 'Publicité'} />
      <AdvertisementPlacement advertisements={sidebarAds} apiOrigin={publicApiOrigin()} title={lang === 'ht' ? 'Patnè nou yo' : lang === 'en' ? 'Our partners' : 'Nos partenaires'} />
    </main>
  )
}
