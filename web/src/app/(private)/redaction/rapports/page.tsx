import { protectedApi, type Report } from '@/lib/private-api'
import { Empty, ListRow, Notice, PageHead } from '../workspace-ui'

export default async function ReportsPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const reports = await protectedApi<Report[]>('/reporting/reports?limit=100', {}, '/redaction/rapports')
  return <main><PageHead section="Reporter / rédaction" title="Rapports" description="Rédigez et soumettez les rapports issus des sujets acceptés." /><Notice searchParams={searchParams} /><section className="workspace-panel"><h2>Rapports disponibles</h2>{reports.length ? reports.map(item => <ListRow key={item.id} href={`/redaction/rapports/${item.id}`} title={item.title} meta={item.language.toUpperCase()} status={item.status} />) : <Empty>Aucun rapport pour le moment. Commencez par une proposition acceptée.</Empty>}</section></main>
}
