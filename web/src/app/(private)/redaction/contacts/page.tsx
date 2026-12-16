import Link from 'next/link'
import { redirect } from 'next/navigation'
import { has, protectedApi } from '@/lib/private-api'
import { requireMe } from '@/lib/workspace'
import { contactDate, type ContactPage } from '@/lib/contacts'
import { Back, Empty, PageHead } from '../workspace-ui'

export default async function ContactsPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const me = await requireMe('/redaction/contacts')
  if (!has(me, 'contact.read')) redirect('/redaction')
  const query = await searchParams
  const status = query.status === 'processed' ? 'processed' : query.status === 'all' ? 'all' : 'new'
  const page = typeof query.page === 'string' && /^[1-9][0-9]{0,3}$/.test(query.page) ? Number(query.page) : 1
  const filters = new URLSearchParams({ limit: '20', offset: String((page - 1) * 20) })
  if (status !== 'all') filters.set('status', status)
  const result = await protectedApi<ContactPage>(`/editorial/contacts?${filters}`, {}, '/redaction/contacts')
  return <main><Back href="/redaction">Vue d’ensemble</Back><PageHead section="Échanges avec les lecteurs" title="Messages à la rédaction" description="File privée des questions, informations et demandes de correction reçues depuis le site." />
    <nav className="workspace-tabs" aria-label="État des messages">{[['new', 'À traiter'], ['processed', 'Traités'], ['all', 'Tous les messages']].map(([value, label]) => <Link key={value} href={`/redaction/contacts?status=${value}`} aria-current={status === value ? 'page' : undefined}>{label}</Link>)}</nav>
    <section className="workspace-panel"><h2>{result.total} message{result.total > 1 ? 's' : ''}</h2>{result.items.length ? result.items.map(item => <article className="workspace-row" key={item.id}><span><Link href={`/redaction/contacts/${item.id}`}><strong>{item.subject}</strong></Link><small>{item.name} · {item.language.toUpperCase()} · {item.status === 'new' ? 'À traiter' : 'Traité'}</small>{item.article_title && <small>Article : {item.article_title}</small>}</span><time dateTime={item.created_at}>{contactDate(item.created_at)}</time></article>) : <Empty>Aucun message pour cette sélection.</Empty>}
      <nav className="reader-pagination" aria-label="Pages des messages">{page > 1 ? <Link href={`/redaction/contacts?status=${status}&page=${page - 1}`}>← Précédent</Link> : <span />}{page * 20 < result.total && <Link href={`/redaction/contacts?status=${status}&page=${page + 1}`}>Suivant →</Link>}</nav>
    </section>
  </main>
}
