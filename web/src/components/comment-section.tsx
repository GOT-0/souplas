'use client'

import { useState, type FormEvent } from 'react'
import Link from 'next/link'

import { postInteractionComment, postInteractionReport } from '@/app/[lang]/articles/[slug]/actions'
import { copy, formatDate, type Language } from '@/lib/locale'
import type { Me } from '@/lib/private-api'
import type { PublicComment } from '@/lib/publications'

const text = {
  fr: { write: 'Participer à la discussion', body: 'Votre commentaire', send: 'Envoyer pour modération', login: 'Connectez-vous pour commenter.', loginLink: 'Se connecter', verify: 'Votre compte doit être actif pour commenter.', forbidden: 'Votre compte ne peut pas commenter pour le moment.', reply: 'Répondre', report: 'Signaler', reason: 'Motif du signalement', category: 'Catégorie', reportSend: 'Envoyer le signalement', follow: 'Suivre mes commentaires', pending: 'Votre commentaire a été reçu et attend sa validation.', invalid: 'Vérifiez les champs puis réessayez.', limited: 'Trop de demandes. Réessayez plus tard.', stale: 'Ce commentaire a changé. Rechargez la page.', unavailable: 'La demande n’a pas pu être envoyée. Réessayez.', sent: 'Signalement reçu.', spam: 'Spam', abuse: 'Abus', hate: 'Propos haineux', off_topic: 'Hors sujet', other: 'Autre' },
  ht: { write: 'Patisipe nan diskisyon an', body: 'Kòmantè ou', send: 'Voye pou moderasyon', login: 'Konekte pou w ka fè kòmantè.', loginLink: 'Konekte', verify: 'Kont ou dwe aktif pou w fè kòmantè.', forbidden: 'Kont ou pa ka fè kòmantè pou kounye a.', reply: 'Reponn', report: 'Siyale', reason: 'Poukisa w ap siyale li?', category: 'Kategori', reportSend: 'Voye siyàlman an', follow: 'Swiv kòmantè mwen yo', pending: 'Nou resevwa kòmantè ou. Li ap tann validasyon.', invalid: 'Verifye sa w ekri yo epi eseye ankò.', limited: 'Twòp demann. Eseye pita.', stale: 'Kòmantè sa a chanje. Rafrechi paj la.', unavailable: 'Nou pa t ka voye demann lan. Eseye ankò.', sent: 'Nou resevwa siyàlman an.', spam: 'Spam', abuse: 'Abi', hate: 'Pawòl rayisman', off_topic: 'Pa sou sijè a', other: 'Lòt' },
  en: { write: 'Join the discussion', body: 'Your comment', send: 'Send for moderation', login: 'Sign in to comment.', loginLink: 'Sign in', verify: 'Your account must be active to comment.', forbidden: 'Your account cannot comment right now.', reply: 'Reply', report: 'Report', reason: 'Reason for reporting', category: 'Category', reportSend: 'Send report', follow: 'Track my comments', pending: 'We received your comment. It is waiting for review.', invalid: 'Check the fields and try again.', limited: 'Too many requests. Try again later.', stale: 'This comment changed. Refresh the page.', unavailable: 'We could not send your request. Try again.', sent: 'Report received.', spam: 'Spam', abuse: 'Abuse', hate: 'Hate speech', off_topic: 'Off topic', other: 'Other' },
} as const

type Props = {
  language: Language
  slug: string
  publicationId: string
  me: Me | null
  comments: PublicComment[]
  replies: Record<string, PublicComment[]>
  available: boolean
  commentStatus?: string
  reportStatus?: string
}

export function CommentSection({ language, publicationId, me, comments, replies, available, commentStatus, reportStatus }: Props) {
  const labels = text[language]
  const canWrite = me === null || (me.status === 'active' && me.permissions.includes('comments.create'))
  const canReport = me === null || (me.status === 'active' && me.permissions.includes('comments.report'))
  const [visibleComments, setVisibleComments] = useState(comments)
  const [visibleReplies, setVisibleReplies] = useState(replies)
  const [message, setMessage] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const notices = ['pending', 'invalid', 'login', 'forbidden', 'limited', 'stale', 'unavailable', 'sent']
  const commentNotice = commentStatus && notices.includes(commentStatus) ? labels[commentStatus as keyof typeof labels] : null
  const reportNotice = reportStatus && notices.includes(reportStatus) ? labels[reportStatus as keyof typeof labels] : null

  async function sendComment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const data = new FormData(form)
    setBusy(true)
    const result = await postInteractionComment(language, publicationId, data)
    setBusy(false)
    if (!result.ok) { setMessage(labels[result.error]); return }
    const parentId = String(data.get('parent_id') ?? '')
    if (parentId) setVisibleReplies(current => ({ ...current, [parentId]: [...(current[parentId] ?? []), result.value] }))
    else setVisibleComments(current => [...current, result.value])
    form.reset()
    setMessage(language === 'ht' ? 'Kòmantè a pibliye.' : language === 'en' ? 'Comment published.' : 'Commentaire publié.')
  }

  async function sendReport(event: FormEvent<HTMLFormElement>, commentId: string) {
    event.preventDefault()
    const form = event.currentTarget
    setBusy(true)
    const result = await postInteractionReport(commentId, new FormData(form))
    setBusy(false)
    setMessage(result.ok ? labels.sent : labels[result.error])
    if (result.ok) form.reset()
  }

  function item(comment: PublicComment, nested: boolean) {
    return <li key={comment.id} className={nested ? 'comment-reply' : undefined}>
      <p className="comment-meta"><strong>{comment.author_display_name}</strong> · <time dateTime={comment.created_at}>{formatDate(comment.created_at, language)}</time></p>
      <p>{comment.body}</p>
      {canReport ? <details className="comment-action"><summary>{labels.report}</summary>
        <form onSubmit={event => void sendReport(event, comment.id)} className="comment-form">
          <input type="hidden" name="version" value={comment.version} />
          <label htmlFor={`report-category-${comment.id}`}>{labels.category}</label>
          <select id={`report-category-${comment.id}`} name="category" required>
            {(['spam', 'abuse', 'hate', 'off_topic', 'other'] as const).map(category => <option key={category} value={category}>{labels[category]}</option>)}
          </select>
          <label htmlFor={`report-reason-${comment.id}`}>{labels.reason}</label>
          <textarea id={`report-reason-${comment.id}`} name="reason" maxLength={2000} rows={3} required />
          <button type="submit" disabled={busy}>{labels.reportSend}</button>
        </form>
      </details> : null}
      {!nested && canWrite ? <details className="comment-action"><summary>{labels.reply}</summary>
        <form onSubmit={event => void sendComment(event)} className="comment-form">
          <input type="hidden" name="parent_id" value={comment.id} />
          <input type="hidden" name="parent_version" value={comment.version} />
          {!me ? <><label htmlFor={`reply-name-${comment.id}`}>{language === 'en' ? 'Nickname' : language === 'ht' ? 'Non ou' : 'Pseudonyme'}</label><input id={`reply-name-${comment.id}`} name="pseudonym" minLength={2} maxLength={100} required /></> : null}
          <label htmlFor={`reply-${comment.id}`}>{labels.body}</label>
          <textarea id={`reply-${comment.id}`} name="body" minLength={1} maxLength={5000} rows={4} required />
          <button type="submit" disabled={busy}>{language === 'en' ? 'Publish reply' : language === 'ht' ? 'Pibliye repons lan' : 'Publier la réponse'}</button>
        </form>
      </details> : null}
      {!nested && visibleReplies[comment.id]?.length ? <ol className="comment-replies">{visibleReplies[comment.id].map(reply => item(reply, true))}</ol> : null}
    </li>
  }

  return <section className="comments" aria-labelledby="comments-heading">
    <h2 id="comments-heading">{copy[language].comments}</h2>
    {available ? visibleComments.length ? <ol className="comment-list">{visibleComments.map(comment => item(comment, false))}</ol> : <p className="comments__empty">{copy[language].noComments}</p> : <p className="comments__empty">{copy[language].commentsUnavailable}</p>}
    {message ? <p className="comment-notice" role="status">{message}</p> : null}
    {reportNotice ? <p className={reportStatus === 'sent' ? 'comment-notice' : 'comment-notice comment-notice--error'} role={reportStatus === 'sent' ? 'status' : 'alert'}>{reportNotice}</p> : null}
    <div className="comment-compose">
      <h3>{labels.write}</h3>
      {commentNotice ? <p className={commentStatus === 'pending' ? 'comment-notice' : 'comment-notice comment-notice--error'} role={commentStatus === 'pending' ? 'status' : 'alert'}>{commentNotice}</p> : null}
      {me && me.status !== 'active' ? <p>{labels.verify}</p>
        : !canWrite ? <p>{labels.forbidden}</p>
        : <form onSubmit={event => void sendComment(event)} className="comment-form">
          {!me ? <><label htmlFor="comment-pseudonym">{language === 'en' ? 'Nickname' : language === 'ht' ? 'Non ou' : 'Pseudonyme'}</label><input id="comment-pseudonym" name="pseudonym" minLength={2} maxLength={100} required /></> : null}
          <label htmlFor="comment-body">{labels.body}</label>
          <textarea id="comment-body" name="body" minLength={1} maxLength={5000} rows={5} required />
          <button type="submit" disabled={busy}>{language === 'en' ? 'Publish comment' : language === 'ht' ? 'Pibliye kòmantè a' : 'Publier le commentaire'}</button>
        </form>}
      {me ? <p><Link className="comment-login" href="/compte/commentaires">{labels.follow}</Link></p> : null}
    </div>
  </section>
}
