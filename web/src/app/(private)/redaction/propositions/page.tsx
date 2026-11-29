import Link from 'next/link'
import { ApiError, has, protectedApi, type Proposal } from '@/lib/private-api'
import { requireMe } from '@/lib/workspace'
import { workspaceAction } from '../actions'
import { Empty, ListRow, Notice, PageHead } from '../workspace-ui'

export default async function ProposalsPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const me = await requireMe()
  const canRead = has(me, 'reporting.read_own') || has(me, 'reporting.read_all')
  let proposals: Proposal[] = []
  let accessDenied = !canRead
  if (canRead) {
    try { proposals = await protectedApi<Proposal[]>('/reporting/proposals?limit=100') }
    catch (error) {
      if (!(error instanceof ApiError && error.status === 403)) throw error
      accessDenied = true
    }
  }
  return <main><PageHead section="Reporter / idées" title="Propositions" description="Déposez un sujet, puis soumettez-le à l’équipe pour décision." /><Notice searchParams={searchParams} />
    {has(me, 'reporting.propose') && <section className="workspace-panel"><h2>Nouvelle proposition</h2><form action={workspaceAction} className="stack-form"><input type="hidden" name="kind" value="proposal-create" /><label>Titre du sujet<input name="title" maxLength={200} required /></label><label>Résumé<textarea name="summary" rows={4} maxLength={10000} required /></label><label>Lieu <small>(facultatif)</small><input name="location" maxLength={200} /></label><button className="primary-button">Créer un brouillon <span>→</span></button></form></section>}
    <section className="workspace-panel"><h2>Sujets disponibles</h2>{accessDenied ? <p role="alert">Accès refusé à la liste des propositions. Votre compte doit disposer du droit de consultation des sujets.</p> : proposals.length ? <div>{proposals.map(item => <ListRow key={item.id} href={`/redaction/propositions/${item.id}`} title={item.title} meta={item.location || 'Sans lieu précisé'} status={item.status} />)}</div> : <Empty>Aucune proposition pour le moment.</Empty>}</section>
    <p className="workspace-footnote"><Link href="/redaction">← Vue d’ensemble</Link></p>
  </main>
}
