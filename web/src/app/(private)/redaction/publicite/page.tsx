import Link from 'next/link'
import { redirect } from 'next/navigation'

import { has, protectedApi, type Advertisement, type Media } from '@/lib/private-api'
import { requireMe } from '@/lib/workspace'
import { Empty, ListRow, Notice, PageHead } from '../workspace-ui'
import { createAdvertisement } from './actions'
import { AdvertisementForm } from './form'

const statuses = { draft: 'Brouillon', active: 'Active', paused: 'Suspendue', archived: 'Archivée' }

export default async function AdvertisingPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const me = await requireMe()
  if (!has(me, 'advertising.read')) redirect('/redaction')
  const query = await searchParams
  const page = typeof query.page === 'string' && /^[1-9][0-9]{0,3}$/.test(query.page) ? Number(query.page) : 1
  const mediaPermission = has(me, 'media.read_all') || has(me, 'media.read_own')
  const [campaigns, media] = await Promise.all([
    protectedApi<Advertisement[]>(`/advertising/campaigns?limit=20&offset=${(page - 1) * 20}`),
    has(me, 'advertising.write') && mediaPermission ? protectedApi<Media[]>('/media?limit=100') : Promise.resolve([]),
  ])
  return <main>
    <PageHead section="Diffusion" title="Publicité" description="Préparez les annonces, leur emplacement et leur calendrier. L’activation demande une validation indépendante." />
    <Notice searchParams={searchParams} />
    <section className="workspace-panel"><h2>Campagnes</h2>
      {campaigns.length ? <div>{campaigns.map(campaign => <ListRow key={campaign.id} href={`/redaction/publicite/${campaign.id}`} title={campaign.headline} meta={`${campaign.advertiser_name} · ${campaign.language.toUpperCase()} · ${campaign.placement} · Version ${campaign.version}`} status={statuses[campaign.status]} />)}</div> : <Empty>Aucune campagne sur cette page.</Empty>}
      <nav className="reader-pagination" aria-label="Pages des campagnes publicitaires">{page > 1 ? <Link href={`/redaction/publicite?page=${page - 1}`}>← Précédent</Link> : <span />}{campaigns.length === 20 ? <Link href={`/redaction/publicite?page=${page + 1}`}>Suivant →</Link> : null}</nav>
    </section>
    {has(me, 'advertising.write') ? <section className="workspace-panel"><h2>Préparer une annonce</h2><p className="admin-meta">La création enregistre un brouillon invisible sur le site public. Une autre personne autorisée doit l’activer.</p>
      <form action={createAdvertisement} className="stack-form campaign-form"><AdvertisementForm media={media} /><button className="primary-button">Créer le brouillon</button></form>
    </section> : null}
  </main>
}
