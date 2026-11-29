import Link from 'next/link'
import { redirect } from 'next/navigation'

import { has, protectedApi, type NewsletterCampaign } from '@/lib/private-api'
import { requireMe } from '@/lib/workspace'
import { Empty, ListRow, Notice, PageHead } from '../workspace-ui'
import { createCampaign } from './actions'
import { ArticlePicker } from './article-picker'

const statuses = { draft: 'Brouillon', queued: 'En file', cancelled: 'Annulée' } as const

export default async function NewsletterPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const me = await requireMe()
  if (!has(me, 'newsletter.read')) redirect('/redaction')
  const query = await searchParams
  const page = typeof query.page === 'string' && /^[1-9][0-9]{0,3}$/.test(query.page) ? Number(query.page) : 1
  const campaigns = await protectedApi<NewsletterCampaign[]>(`/newsletter/campaigns?limit=20&offset=${(page - 1) * 20}`)
  return <main>
    <PageHead section="Diffusion" title="Newsletter" description="Préparez les éditions par langue. La mise en file exige une validation indépendante et une audience confirmée." action={has(me, 'newsletter.subscribers.read') ? <Link className="workspace-back" href="/redaction/administration/abonnements">Voir les abonnements</Link> : undefined} />
    <Notice searchParams={searchParams} />
    <section className="workspace-panel"><h2>Campagnes</h2>
      {campaigns.length ? <div>{campaigns.map(campaign => <ListRow key={campaign.id} href={`/redaction/newsletter/${campaign.id}`} title={campaign.subject} meta={`${campaign.language.toUpperCase()} · ${campaign.articles.length} article(s) · ${campaign.recipient_count} destinataire(s)`} status={statuses[campaign.status]} />)}</div> : <Empty>Aucune campagne sur cette page.</Empty>}
      <nav className="reader-pagination" aria-label="Pages des campagnes">{page > 1 ? <Link href={`/redaction/newsletter?page=${page - 1}`}>← Précédent</Link> : <span />}{campaigns.length === 20 ? <Link href={`/redaction/newsletter?page=${page + 1}`}>Suivant →</Link> : null}</nav>
    </section>
    {has(me, 'newsletter.write') ? <section className="workspace-panel"><h2>Préparer une campagne</h2><p className="admin-meta">Ce formulaire crée un brouillon. Aucun email ne part avant sa mise en file par un autre administrateur autorisé.</p>
      <form action={createCampaign} className="stack-form campaign-form">
        <label>Objet<input name="subject" maxLength={200} required /></label>
        <label>Introduction<textarea name="introduction" rows={5} maxLength={5000} required /></label>
        <ArticlePicker />
        <button className="primary-button">Créer le brouillon</button>
      </form>
    </section> : null}
  </main>
}
