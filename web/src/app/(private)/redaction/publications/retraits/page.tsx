import Link from 'next/link'
import { notFound } from 'next/navigation'
import { has, protectedApi, type WithdrawalRequest } from '@/lib/private-api'
import { requireMe } from '@/lib/workspace'
import { Back, Empty, PageHead } from '../../workspace-ui'
import { withdrawalLabels } from '../[id]/withdrawals'

const path = '/redaction/publications/retraits'
const pageSize = 20
const date = new Intl.DateTimeFormat('fr', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'America/Port-au-Prince' })

export default async function WithdrawalsPage({ searchParams }: {
  searchParams: Promise<{ status?: string; offset?: string; publication_id?: string }>
}) {
  const me = await requireMe(path)
  if (!has(me, 'publications.request_withdrawal')) notFound()
  const { status = 'pending', offset: rawOffset, publication_id } = await searchParams
  if (!['pending', 'accepted', 'refused', 'all'].includes(status)) notFound()
  const offset = Number(rawOffset ?? 0)
  if (!Number.isSafeInteger(offset) || offset < 0) notFound()
  const filters = new URLSearchParams()
  if (status !== 'all') filters.set('status', status)
  if (publication_id) filters.set('publication_id', publication_id)
  const items = await protectedApi<WithdrawalRequest[]>(
    `/editorial/withdrawal-requests?${filters}&limit=${pageSize + 1}&offset=${offset}`, {}, path)
  const link = (state: string, start = 0) => {
    const query = new URLSearchParams({ status: state, offset: String(start) })
    if (publication_id) query.set('publication_id', publication_id)
    return `${path}?${query}`
  }
  return <main><Back href="/redaction/publications">Publications</Back>
    <PageHead section="Rédaction" title="Demandes de retrait" description="Suivez les demandes et les décisions d’archivage." />
    <section className="workspace-panel">
      <nav aria-label="État des demandes">{Object.entries({ ...withdrawalLabels, all: 'Toutes' }).map(([key, label]) =>
        <Link className="secondary-button" aria-current={key === status ? 'page' : undefined} href={link(key)} key={key}>{label}</Link>)}</nav>
      {items.slice(0, pageSize).map(item => <article className="translation-block" key={item.id}>
        <h2><Link href={`/redaction/publications/${item.publication_id}`}>{item.publication_title}</Link></h2>
        <p>{withdrawalLabels[item.status]} · Version visée {item.public_version} · {date.format(new Date(item.requested_at))}</p>
        <p>{item.reason}</p>
        {item.decided_at && <p>Décision du {date.format(new Date(item.decided_at))} · {item.decision_reason}</p>}
      </article>)}
      {!items.length && <Empty>Aucune demande pour cette sélection.</Empty>}
      {offset > 0 && <Link href={link(status, Math.max(0, offset - pageSize))}>Précédent</Link>}
      {items.length > pageSize && <Link href={link(status, offset + pageSize)}>Suivant</Link>}
    </section>
  </main>
}
