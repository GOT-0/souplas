import Link from 'next/link'
import { redirect } from 'next/navigation'
import { has, protectedApi, type AssignedTranslation } from '@/lib/private-api'
import { requireMe } from '@/lib/workspace'
import { Empty, PageHead } from '../workspace-ui'

export default async function AssignedTranslationsPage() {
  const me = await requireMe('/redaction/traductions')
  if (!has(me, 'translations.read_assigned')) redirect('/redaction')
  const items = await protectedApi<AssignedTranslation[]>('/editorial/assigned-translations', {}, '/redaction/traductions')
  return <main>
    <PageHead section="Rédaction / traductions" title="Traductions attribuées" description="Travaillez sur la version source approuvée qui vous a été attribuée." />
    <section className="workspace-panel">
      {items.length ? items.map(item => <article className="workspace-row" key={`${item.publication_id}-${item.translation.language}`}>
        <span><Link href={`/redaction/traductions/${item.publication_id}/${item.translation.language}`}><strong>{item.translation.title}</strong></Link><small>{item.translation.language.toUpperCase()} · {item.workflow.status} · source v{item.workflow.source_version}</small></span>
        <Link href={`/redaction/traductions/${item.publication_id}/${item.translation.language}`}>Ouvrir →</Link>
      </article>) : <Empty>Aucune traduction attribuée.</Empty>}
    </section>
  </main>
}
