import Link from 'next/link'
import { notFound, redirect } from 'next/navigation'

import { ApiError, has, protectedApi, type Advertisement, type AdvertisementEvent, type Media } from '@/lib/private-api'
import { requireMe } from '@/lib/workspace'
import { Back, Empty, Notice, PageHead } from '../../workspace-ui'
import { transitionAdvertisement, updateAdvertisement } from '../actions'
import { AdvertisementForm } from '../form'

const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
const statuses = { draft: 'Brouillon', active: 'Active', paused: 'Suspendue', archived: 'Archivée' }
const eventLabels: Record<string, string> = { 'advertisement.created': 'Brouillon créé', 'advertisement.updated': 'Contenu modifié', 'advertisement.activated': 'Annonce activée', 'advertisement.paused': 'Annonce suspendue', 'advertisement.archived': 'Annonce archivée' }
function date(value: string): string { return new Intl.DateTimeFormat('fr-FR', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'America/Port-au-Prince' }).format(new Date(value)) }

export default async function AdvertisingDetailPage({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const me = await requireMe()
  if (!has(me, 'advertising.read')) redirect('/redaction')
  const { id } = await params
  if (!uuid.test(id)) notFound()
  const query = await searchParams
  const eventPage = typeof query.eventPage === 'string' && /^[1-9][0-9]{0,3}$/.test(query.eventPage) ? Number(query.eventPage) : 1
  const mediaPermission = has(me, 'media.read_all') || has(me, 'media.read_own')
  let campaign: Advertisement
  try { campaign = await protectedApi<Advertisement>(`/advertising/campaigns/${id}`) }
  catch (error) { if (error instanceof ApiError && error.status === 404) notFound(); throw error }
  const [events, media] = await Promise.all([
    protectedApi<AdvertisementEvent[]>(`/advertising/campaigns/${id}/events?limit=20&offset=${(eventPage - 1) * 20}`),
    ['draft', 'paused'].includes(campaign.status) && has(me, 'advertising.write') && mediaPermission ? protectedApi<Media[]>('/media?limit=100') : Promise.resolve([]),
  ])
  const target = `/redaction/publicite/${id}`
  return <main>
    <Back href="/redaction/publicite">Publicité</Back>
    <PageHead section={`Publicité · ${statuses[campaign.status]}`} title={campaign.headline} description={`${campaign.advertiser_name} · Version ${campaign.version} · ${campaign.language.toUpperCase()}`} />
    <Notice searchParams={searchParams} />
    <section className="workspace-panel"><h2>Annonce et calendrier</h2>
      <p className="long-text">{campaign.description || 'Aucune description.'}</p>
      <dl className="ad-facts"><div><dt>Destination</dt><dd><a href={campaign.destination_url} target="_blank" rel="noopener noreferrer">{campaign.destination_url}</a></dd></div><div><dt>Emplacement</dt><dd>{campaign.placement}</dd></div><div><dt>Priorité</dt><dd>{campaign.priority}</dd></div><div><dt>Début</dt><dd>{date(campaign.starts_at)} (Haïti)</dd></div><div><dt>Fin</dt><dd>{date(campaign.ends_at)} (Haïti)</dd></div><div><dt>Image</dt><dd>{campaign.media_id ? `${campaign.alt_text} · ${campaign.media_id}` : 'Aucune'}</dd></div></dl>
      <p className="admin-meta">Une campagne active n’est visible sur le site que pendant son intervalle programmé.</p>
    </section>
    {['draft', 'paused'].includes(campaign.status) && has(me, 'advertising.write') ? <section className="workspace-panel"><h2>Modifier le brouillon</h2><p className="admin-meta">La modification crée une nouvelle version et remet une campagne suspendue en brouillon.</p>
      <form action={updateAdvertisement} className="stack-form campaign-form"><input type="hidden" name="id" value={id} /><input type="hidden" name="version" value={campaign.version} /><AdvertisementForm campaign={campaign} media={media} /><button className="secondary-button">Enregistrer la nouvelle version</button></form>
    </section> : null}
    {has(me, 'advertising.manage') && campaign.status !== 'archived' ? <section className="workspace-panel"><h2>Décision</h2>
      {['draft', 'paused'].includes(campaign.status) ? campaign.created_by === me.id && !has(me, 'super_admin.manage') ? <p>Une autre personne autorisée doit activer cette annonce. L’API vérifie également qu’elle n’a jamais modifié son contenu.</p> : <form action={transitionAdvertisement} className="stack-form"><input type="hidden" name="id" value={id} /><input type="hidden" name="version" value={campaign.version} /><input type="hidden" name="operation" value="activate" /><label>Motif de l’activation<textarea name="reason" rows={2} maxLength={2000} required /></label><button className="primary-button">Activer l’annonce</button></form> : null}
      {campaign.status === 'active' ? <form action={transitionAdvertisement} className="stack-form separated-form"><input type="hidden" name="id" value={id} /><input type="hidden" name="version" value={campaign.version} /><input type="hidden" name="operation" value="pause" /><label>Motif de la suspension<textarea name="reason" rows={2} maxLength={2000} required /></label><button className="secondary-button">Suspendre l’annonce</button></form> : null}
      <form action={transitionAdvertisement} className="stack-form separated-form"><input type="hidden" name="id" value={id} /><input type="hidden" name="version" value={campaign.version} /><input type="hidden" name="operation" value="archive" /><p className="admin-meta">L’archivage est définitif et retire l’annonce du site.</p><label>Motif de l’archivage<textarea name="reason" rows={2} maxLength={2000} required /></label><label className="checkbox-label"><input type="checkbox" required />Je confirme l’archivage définitif.</label><button className="secondary-button">Archiver l’annonce</button></form>
    </section> : null}
    <section className="workspace-panel"><h2>Historique</h2>{events.length ? <ol className="subscription-events">{events.map(event => <li key={event.id}><strong>{eventLabels[event.action] ?? event.action}</strong><span>Version {event.version} · {date(event.occurred_at)} · acteur {event.actor_id.slice(0, 8)}</span>{event.details.reason ? <span>Motif : {event.details.reason}</span> : null}</li>)}</ol> : <Empty>Aucun événement sur cette page.</Empty>}
      <nav className="reader-pagination" aria-label="Pages de l’historique">{eventPage > 1 ? <Link href={`${target}?eventPage=${eventPage - 1}`}>← Précédent</Link> : <span />}{events.length === 20 ? <Link href={`${target}?eventPage=${eventPage + 1}`}>Suivant →</Link> : null}</nav>
    </section>
  </main>
}
