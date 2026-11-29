import Link from 'next/link'
import { notFound, redirect } from 'next/navigation'

import { has, protectedApi, type NewsletterCampaign, type NewsletterEvent } from '@/lib/private-api'
import { requireMe } from '@/lib/workspace'
import { Back, Empty, Notice, PageHead } from '../../workspace-ui'
import { cancelCampaign, queueCampaign, updateCampaign } from '../actions'
import { ArticlePicker } from '../article-picker'

const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
const statuses = { draft: 'Brouillon', queued: 'En file', cancelled: 'Annulée' } as const
const eventLabels: Record<string, string> = { 'campaign.created': 'Brouillon créé', 'campaign.updated': 'Contenu modifié', 'campaign.queued': 'Mise en file', 'campaign.cancelled': 'Campagne annulée' }

export default async function CampaignPage({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const me = await requireMe()
  if (!has(me, 'newsletter.read')) redirect('/redaction')
  const { id } = await params
  if (!uuid.test(id)) notFound()
  const query = await searchParams
  const eventPage = typeof query.eventPage === 'string' && /^[1-9][0-9]{0,3}$/.test(query.eventPage) ? Number(query.eventPage) : 1
  const [campaign, events] = await Promise.all([
    protectedApi<NewsletterCampaign>(`/newsletter/campaigns/${id}`),
    protectedApi<NewsletterEvent[]>(`/newsletter/campaigns/${id}/events?limit=20&offset=${(eventPage - 1) * 20}`),
  ])
  const target = `/redaction/newsletter/${id}`
  return <main>
    <Back href="/redaction/newsletter">Newsletter</Back>
    <PageHead section={`Newsletter · ${statuses[campaign.status]}`} title={campaign.subject} description={`${campaign.language.toUpperCase()} · Version ${campaign.version} · ${campaign.articles.length} article(s)`} />
    <Notice searchParams={searchParams} />
    <section className="workspace-panel"><h2>Contenu retenu</h2><p className="long-text">{campaign.introduction}</p>
      <ol className="newsletter-campaign-articles">{campaign.articles.map(article => <li key={article.publication_id}><Link href={`/${campaign.language}/articles/${encodeURIComponent(article.slug)}`}>{article.title}</Link><p>{article.excerpt}</p><small>Révision publiée {article.source_revision}</small></li>)}</ol>
      {campaign.status !== 'draft' ? <p className="admin-meta">{campaign.recipient_count} destinataire(s) au moment de la mise en file · Envoyés : {campaign.deliveries.sent ?? 0} · En attente : {campaign.deliveries.pending ?? 0} · Échecs : {campaign.deliveries.failed ?? 0} · Écartés : {campaign.deliveries.discarded ?? 0}</p> : null}
    </section>
    {campaign.status === 'draft' && has(me, 'newsletter.write') ? <section className="workspace-panel"><h2>Modifier le brouillon</h2><p className="admin-meta">Chaque modification crée une nouvelle version. Les articles doivent être toujours publiés dans cette langue.</p>
      <form action={updateCampaign} className="stack-form campaign-form"><input type="hidden" name="id" value={id} /><input type="hidden" name="version" value={campaign.version} />
        <label>Objet<input name="subject" defaultValue={campaign.subject} maxLength={200} required /></label>
        <label>Introduction<textarea name="introduction" defaultValue={campaign.introduction} rows={5} maxLength={5000} required /></label>
        <ArticlePicker initialLanguage={campaign.language} initialSelected={campaign.articles.map(article => ({ id: article.publication_id, title: article.title }))} />
        <button className="secondary-button">Enregistrer la nouvelle version</button>
      </form>
    </section> : null}
    {campaign.status === 'draft' && has(me, 'newsletter.send') ? <section className="workspace-panel"><h2>Valider l’envoi</h2>
      {campaign.created_by === me.id && !has(me, 'super_admin.manage') ? <p>Une autre personne autorisée doit mettre cette campagne en file. L’API vérifie aussi que cette personne n’a pas modifié le contenu.</p>
        : <form action={queueCampaign} className="stack-form"><input type="hidden" name="id" value={id} /><input type="hidden" name="version" value={campaign.version} /><p>La mise en file capture les abonnés confirmés de cette langue. Le worker SMTP enverra ensuite les messages.</p><label className="checkbox-label"><input type="checkbox" required />J’ai relu le contenu et je confirme la mise en file.</label><button className="primary-button">Mettre en file</button></form>}
    </section> : null}
    {campaign.status !== 'cancelled' && has(me, 'newsletter.send') ? <section className="workspace-panel"><h2>Annuler la campagne</h2><p className="admin-meta">L’annulation écarte les messages encore en attente. Les emails déjà envoyés ne peuvent pas être rappelés.</p>
      <form action={cancelCampaign} className="stack-form"><input type="hidden" name="id" value={id} /><input type="hidden" name="version" value={campaign.version} /><label>Motif de l’annulation<textarea name="reason" rows={3} maxLength={2000} required /></label><button className="secondary-button">Annuler la campagne</button></form>
    </section> : null}
    <section className="workspace-panel"><h2>Historique</h2>{events.length ? <ol className="subscription-events">{events.map(event => <li key={event.version}><strong>{eventLabels[event.action] ?? event.action}</strong><span>Version {event.version} · {new Intl.DateTimeFormat('fr-FR', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(event.occurred_at))}</span>{typeof event.details.reason === 'string' && event.details.reason ? <span>Motif : {event.details.reason}</span> : null}</li>)}</ol> : <Empty>Aucun événement sur cette page.</Empty>}
      <nav className="reader-pagination" aria-label="Pages de l’historique">{eventPage > 1 ? <Link href={`${target}?eventPage=${eventPage - 1}`}>← Précédent</Link> : <span />}{events.length === 20 ? <Link href={`${target}?eventPage=${eventPage + 1}`}>Suivant →</Link> : null}</nav>
    </section>
  </main>
}
