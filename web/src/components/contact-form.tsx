'use client'

import Link from 'next/link'
import { useActionState, useEffect, useRef, useState } from 'react'
import { sendContact, type ContactState } from '@/app/[lang]/informations/contact-action'
import { contactCopy } from '@/lib/contact-copy'
import type { Language } from '@/lib/locale'

export function ContactForm({ language, requestId, article }: { language: Language; requestId: string; article?: { id: string; title: string; slug: string } }) {
  const text = contactCopy[language]
  async function submit(previous: ContactState, data: FormData): Promise<ContactState> {
    try { return await sendContact(language, previous, data) }
    catch { return { kind: 'failed' } }
  }
  const [state, action, pending] = useActionState(submit, { kind: 'idle' } as ContactState)
  const [fields, setFields] = useState({ name: '', email: '', subject: '', message: '' })
  const notice = useRef<HTMLDivElement>(null)
  useEffect(() => { if (state.kind !== 'idle') notice.current?.focus() }, [state])
  if (state.kind === 'success') return <div className="contact-result" role="status" tabIndex={-1} ref={notice}><h2>{text.success}</h2><p>{text.reference} : <strong>{state.reference}</strong></p>{article && <p><Link href={`/${language}/articles/${article.slug}`}>{article.title} →</Link></p>}</div>
  return <section className="contact-form-section"><h2>{text.heading}</h2>
    {article && <p className="contact-article">{text.article} : <Link href={`/${language}/articles/${article.slug}`}>{article.title}</Link></p>}
    <p id="contact-privacy">{text.privacy} <Link href={`/${language}/informations/confidentialite`}>{text.privacyLink} ↗</Link></p>
    {state.kind !== 'idle' && <div role="alert" tabIndex={-1} ref={notice} className="contact-error">{text[state.kind]}</div>}
    <form action={action} className="contact-form" aria-describedby="contact-privacy">
      <input type="hidden" name="request_id" value={requestId} /><input type="hidden" name="publication_id" value={article?.id ?? ''} />
      <div className="contact-honeypot" aria-hidden="true"><label>Website<input name="website" autoComplete="off" tabIndex={-1} maxLength={200} /></label></div>
      <div className="contact-field"><label htmlFor="contact-name">{text.name}</label><input id="contact-name" name="name" autoComplete="name" required maxLength={200} value={fields.name} onChange={e => setFields({ ...fields, name: e.target.value })} /></div>
      <div className="contact-field"><label htmlFor="contact-email">{text.email}</label><input id="contact-email" name="email" type="email" autoComplete="email" required maxLength={320} value={fields.email} onChange={e => setFields({ ...fields, email: e.target.value })} /></div>
      <div className="contact-field"><label htmlFor="contact-subject">{text.subject}</label><input id="contact-subject" name="subject" required maxLength={200} value={fields.subject} onChange={e => setFields({ ...fields, subject: e.target.value })} /></div>
      <div className="contact-field"><label htmlFor="contact-message">{text.message}</label><textarea id="contact-message" name="message" required minLength={10} maxLength={10000} rows={8} value={fields.message} onChange={e => setFields({ ...fields, message: e.target.value })} /></div>
      <button type="submit" disabled={pending}>{pending ? text.sending : text.send} →</button>
    </form>
  </section>
}
