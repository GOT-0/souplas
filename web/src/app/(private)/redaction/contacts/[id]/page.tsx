import Link from 'next/link'
import { notFound, redirect } from 'next/navigation'
import { ApiError, has, protectedApi } from '@/lib/private-api'
import { requireMe } from '@/lib/workspace'
import { contactDate, type ContactDetail } from '@/lib/contacts'
import { Back, PageHead } from '../../workspace-ui'
import { changeContactStatus } from '../actions'

export default async function ContactMessagePage({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<{ saved?: string; error?: string }> }) {
  const { id } = await params
  if (!/^[0-9a-f-]{36}$/i.test(id)) notFound()
  const target = `/redaction/contacts/${id}` as const
  const me = await requireMe(target)
  if (!has(me, 'contact.read')) redirect('/redaction')
  let message: ContactDetail
  try { message = await protectedApi<ContactDetail>(`/editorial/contacts/${id}`, {}, target) }
  catch (error) { if (error instanceof ApiError && error.status === 404) notFound(); throw error }
  const query = await searchParams
  const labels: Record<string, string> = { 'contact.received': 'Message reçu', 'contact.processed': 'Marqué comme traité', 'contact.reopened': 'Remis à traiter' }
  return <main><Back href="/redaction/contacts">Messages à la rédaction</Back><PageHead section={`Message privé / ${message.language.toUpperCase()}`} title={message.subject} description={`Reçu le ${contactDate(message.created_at)} · référence ${message.id}`} />
    {query.saved && <p role="status" className="form-notice">État du message enregistré.</p>}
    {query.error && <p role="alert" className="form-notice form-notice--error">L’état n’a pas pu être enregistré. Vérifiez vos droits et la dernière version avant de réessayer.</p>}
    <section className="workspace-panel"><h2>Message reçu</h2><p className="status-pill">{message.status === 'new' ? 'À traiter' : 'Traité'} · version {message.version}</p><p>Coordonnées fournies par l’expéditeur : <strong>{message.name}</strong> · <a href={`mailto:${message.email}`}>{message.email}</a></p><p className="long-text">{message.message}</p>
      {message.publication_id && <div className="separated-form"><h3>Article concerné au moment de l’envoi</h3><p>{message.article_title} · version publique {message.article_version}</p><Link href={`/redaction/publications/${message.publication_id}`}>Ouvrir la fiche de l’article →</Link></div>}
      {has(me, 'contact.manage') && <form action={changeContactStatus} className="stack-form separated-form"><input type="hidden" name="id" value={id} /><input type="hidden" name="version" value={message.version} /><input type="hidden" name="status" value={message.status === 'new' ? 'processed' : 'new'} /><button className="secondary-button">{message.status === 'new' ? 'Marquer comme traité' : 'Remettre à traiter'}</button><small>Le changement d’état n’envoie pas de réponse à l’expéditeur.</small></form>}
    </section>
    <section className="workspace-panel"><h2>Historique du traitement</h2>{message.events.map(event => <p key={event.version}>{labels[event.action] ?? event.action} · {contactDate(event.occurred_at)}{event.actor_id ? ` · acteur ${event.actor_id}` : ''}</p>)}</section>
  </main>
}
