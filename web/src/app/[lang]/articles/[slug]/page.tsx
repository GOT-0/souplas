import type { Metadata } from 'next'
import Image from 'next/image'
import Link from 'next/link'
import { notFound } from 'next/navigation'

import { copy, formatDate, isLanguage } from '@/lib/locale'
import { demoArticle } from '@/lib/demo-articles'
import { getComments, getPublication, type PublicMedia } from '@/lib/publications'
import { ApiError, has, protectedApi, readSession, type Me } from '@/lib/private-api'
import { submitComment } from './actions'

export const dynamic = 'force-dynamic'

type Props = { params: Promise<{ lang: string; slug: string }>; searchParams: Promise<{ comment?: string; preview?: string }> }

const commentCopy = {
  fr: { write: 'Participer à la discussion', body: 'Votre commentaire', send: 'Envoyer pour modération', login: 'Connectez-vous pour commenter.', loginLink: 'Se connecter', verify: 'Votre adresse email doit être vérifiée avant de commenter.', pending: 'Votre commentaire a été reçu et attend sa validation.', invalid: 'Écrivez un commentaire de 1 à 5 000 caractères.', forbidden: 'Votre compte ne peut pas commenter pour le moment.', limited: 'Trop de commentaires envoyés. Réessayez plus tard.', unavailable: 'Le commentaire n’a pas pu être envoyé. Réessayez.' },
  ht: { write: 'Patisipe nan diskisyon an', body: 'Kòmantè ou', send: 'Voye pou moderasyon', login: 'Konekte pou w ka fè kòmantè.', loginLink: 'Konekte', verify: 'Adrès imel ou dwe verifye anvan ou fè kòmantè.', pending: 'Nou resevwa kòmantè ou. Li ap tann validasyon.', invalid: 'Ekri yon kòmantè ki gen ant 1 ak 5 000 karaktè.', forbidden: 'Kont ou pa ka fè kòmantè pou kounye a.', limited: 'Ou voye twòp kòmantè. Eseye ankò pita.', unavailable: 'Nou pa t ka voye kòmantè a. Eseye ankò.' },
  en: { write: 'Join the discussion', body: 'Your comment', send: 'Send for moderation', login: 'Sign in to comment.', loginLink: 'Sign in', verify: 'Your email address must be verified before you can comment.', pending: 'We received your comment. It is waiting for review.', invalid: 'Write a comment between 1 and 5,000 characters.', forbidden: 'Your account cannot comment right now.', limited: 'Too many comments sent. Please try again later.', unavailable: 'We could not send your comment. Please try again.' },
} as const

export async function generateMetadata({ params, searchParams }: Props): Promise<Metadata> {
  const { lang, slug } = await params
  if (!isLanguage(lang)) return {}
  const { preview } = await searchParams
  const article = process.env.NODE_ENV === 'development' && preview === '1' ? demoArticle(lang, slug) : await getPublication(lang, slug)
  if (!article) return { title: copy[lang].notFound }
  return { title: article.title, description: article.excerpt }
}

function MediaFigure({ media, cover = false, demo = false }: { media: PublicMedia; cover?: boolean; demo?: boolean }) {
  if (!/^\/api\/v1\/media\/[0-9a-f-]+\/content$/.test(media.url) && !(demo && /^\/demo\/(mache|jen|kot)\.png$/.test(media.url))) return null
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
  const { comment: commentStatus, preview } = await searchParams
  const isPreview = process.env.NODE_ENV === 'development' && preview === '1'
  const article = isPreview ? demoArticle(lang, slug) : await getPublication(lang, slug)
  if (!article) notFound()
  const labels = copy[lang]
  const commentLabels = commentCopy[lang]
  const session = isPreview ? null : await readSession()
  let me: Me | null = null
  if (session) {
    try { me = await protectedApi<Me>('/auth/me') }
    catch (error) { if (!(error instanceof ApiError && error.status === 401)) throw error }
  }
  const media = [...article.media].sort((a, b) => a.position - b.position)
  const cover = media.find((item) => item.is_cover) ?? media[0]
  const remaining = media.filter((item) => item.media_id !== cover?.media_id)
  const paragraphs = article.body.split(/\n\s*\n/).filter(Boolean)

  let comments: Awaited<ReturnType<typeof getComments>> = []
  let commentsAvailable = true
  if (!isPreview) {
    try {
      comments = await getComments(article.id, lang)
    } catch {
      commentsAvailable = false
    }
  }

  return (
    <main className="article-shell">
      {isPreview ? <p className="demo-article-note">{lang === 'ht' ? 'APÈSI · ATIK FIKTIF' : lang === 'fr' ? 'APERÇU · ARTICLE FICTIF' : 'PREVIEW · FICTIONAL ARTICLE'}</p> : null}
      <Link className="back-link" href={`/${lang}${isPreview ? '?preview=1' : ''}`}>← {labels.back}</Link>
      <article>
        <header className="article-header">
          <p className="article-date">{labels.published} <time dateTime={article.published_at}>{formatDate(article.published_at, lang)}</time></p>
          <h1>{article.title}</h1>
          <p className="article-deck">{article.excerpt}</p>
        </header>
        {cover ? <MediaFigure media={cover} cover demo={isPreview} /> : null}
        <div className="article-body">
          {paragraphs.map((paragraph, index) => <p key={index}>{paragraph.trim()}</p>)}
          {remaining.map((item) => <MediaFigure key={item.media_id} media={item} demo={isPreview} />)}
        </div>
      </article>
      {!isPreview ? <section className="comments" aria-labelledby="comments-heading">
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
        <div className="comment-compose">
          <h3>{commentLabels.write}</h3>
          {commentStatus && commentStatus in commentLabels && commentStatus !== 'write' && commentStatus !== 'body' && commentStatus !== 'send' && commentStatus !== 'loginLink' && commentStatus !== 'verify' ? (
            <p className={commentStatus === 'pending' ? 'comment-notice' : 'comment-notice comment-notice--error'} role={commentStatus === 'pending' ? 'status' : 'alert'}>{commentLabels[commentStatus as keyof typeof commentLabels]}</p>
          ) : null}
          {!me ? <p>{commentLabels.login} <Link className="comment-login" href={`/compte/connexion?next=${encodeURIComponent(`/${lang}/articles/${slug}`)}`}>{commentLabels.loginLink}</Link></p>
            : !me.email_verified ? <p>{commentLabels.verify}</p>
            : !has(me, 'comments.create') ? <p>{commentLabels.forbidden}</p>
            : <form action={submitComment.bind(null, lang, slug, article.id)} className="comment-form">
              <label htmlFor="comment-body">{commentLabels.body}</label>
              <textarea id="comment-body" name="body" minLength={1} maxLength={5000} rows={5} required />
              <button type="submit">{commentLabels.send}</button>
            </form>}
        </div>
      </section> : null}
    </main>
  )
}
