import type { Metadata } from 'next'
import Image from 'next/image'
import Link from 'next/link'
import { notFound } from 'next/navigation'

import { copy, formatDate, isLanguage } from '@/lib/locale'
import { getComments, getPublication, type PublicMedia } from '@/lib/publications'

export const dynamic = 'force-dynamic'

type Props = { params: Promise<{ lang: string; slug: string }> }

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { lang, slug } = await params
  if (!isLanguage(lang)) return {}
  const article = await getPublication(lang, slug)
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

export default async function ArticlePage({ params }: Props) {
  const { lang, slug } = await params
  if (!isLanguage(lang)) notFound()
  const article = await getPublication(lang, slug)
  if (!article) notFound()
  const labels = copy[lang]
  const media = [...article.media].sort((a, b) => a.position - b.position)
  const cover = media.find((item) => item.is_cover) ?? media[0]
  const remaining = media.filter((item) => item.media_id !== cover?.media_id)
  const paragraphs = article.body.split(/\n\s*\n/).filter(Boolean)

  let comments: Awaited<ReturnType<typeof getComments>> = []
  let commentsAvailable = true
  try {
    comments = await getComments(article.id, lang)
  } catch {
    commentsAvailable = false
  }

  return (
    <main className="article-shell">
      <Link className="back-link" href={`/${lang}`}>← {labels.back}</Link>
      <article>
        <header className="article-header">
          <p className="article-date">{labels.published} <time dateTime={article.published_at}>{formatDate(article.published_at, lang)}</time></p>
          <h1>{article.title}</h1>
          <p className="article-deck">{article.excerpt}</p>
        </header>
        {cover ? <MediaFigure media={cover} cover /> : null}
        <div className="article-body">
          {paragraphs.map((paragraph, index) => <p key={index}>{paragraph.trim()}</p>)}
          {remaining.map((item) => <MediaFigure key={item.media_id} media={item} />)}
        </div>
      </article>
      <section className="comments" aria-labelledby="comments-heading">
        <h2 id="comments-heading">{labels.comments}</h2>
        {commentsAvailable ? (
          comments.length > 0 ? (
            <ol>{comments.map((comment) => (
              <li key={comment.id}>
                <p className="comment-meta"><strong>{comment.author_display_name}</strong> · <time dateTime={comment.created_at}>{formatDate(comment.created_at, lang)}</time></p>
                <p>{comment.body}</p>
              </li>
            ))}</ol>
          ) : <p className="comments__empty">{labels.noComments}</p>
        ) : <p className="comments__empty">{labels.commentsUnavailable}</p>}
      </section>
    </main>
  )
}
