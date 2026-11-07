import { protectedApi, type Publication } from '@/lib/private-api'
import { Empty, ListRow, Notice, PageHead } from '../workspace-ui'

export default async function PublicationsPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const publications = await protectedApi<Publication[]>('/editorial/publications?limit=100')
  return <main><PageHead section="Édition / articles" title="Publications" description="Préparez les traductions, soumettez à la validation et suivez la mise en ligne." /><Notice searchParams={searchParams} /><section className="workspace-panel"><h2>Articles en cours</h2>{publications.length ? publications.map(item => <ListRow key={item.id} href={`/redaction/publications/${item.id}`} title={item.title} meta={item.languages.join(' · ').toUpperCase()} status={item.status} />) : <Empty>Aucune publication pour le moment. Acceptez un rapport pour créer un article.</Empty>}</section></main>
}
