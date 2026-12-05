import { randomUUID } from 'node:crypto'
import Link from 'next/link'
import { has, protectedApi, type Me, type Publication, type WithdrawalRequest } from '@/lib/private-api'
import { PendingButton } from '@/components/pending-button'
import { workspaceAction } from '../../actions'

export const withdrawalLabels = { pending: 'En attente', accepted: 'Retrait accepté', refused: 'Retrait refusé' }

function WithdrawalForm({ publication, kind, label, requestId }: {
  publication: Publication
  kind: 'withdrawal-request' | 'withdrawal-accept' | 'withdrawal-refuse' | 'publication-withdraw'
  label: string
  requestId?: string
}) {
  const archive = kind === 'withdrawal-accept' || kind === 'publication-withdraw'
  return <form action={workspaceAction} className="stack-form separated-form">
    <input type="hidden" name="id" value={publication.id} />
    <input type="hidden" name="kind" value={kind} />
    <input type="hidden" name="version" value={publication.version} />
    {requestId && <input type="hidden" name="request_id" value={requestId} />}
    <label>{kind === 'withdrawal-refuse' ? 'Motif du refus' : 'Motif du retrait'}
      <textarea name="reason" rows={2} maxLength={2000} required />
    </label>
    {archive && <label className="checkbox-label"><input type="checkbox" name="confirmation" value="yes" required /> Je confirme le retrait de toutes les langues du site public.</label>}
    <PendingButton label={label} pendingLabel="Enregistrement…" />
  </form>
}

export async function ArticleWithdrawals({ publication, me }: { publication: Publication; me: Me }) {
  const canRequest = has(me, 'publications.request_withdrawal')
  const canDecide = has(me, 'super_admin.manage') && has(me, 'publications.withdraw')
  if (!canRequest && !canDecide) return null
  const history = canRequest ? await protectedApi<WithdrawalRequest[]>(
    `/editorial/withdrawal-requests?publication_id=${publication.id}&limit=5`, {}, `/redaction/publications/${publication.id}`
  ) : []
  const pending = history.find(item => item.status === 'pending')
  if (!publication.published_version && !history.length) return null
  return <section className="workspace-panel"><h2>Retrait et archivage</h2>
    {publication.published_version && <p>Version actuellement en ligne : {publication.published_version}.</p>}
    {history.map(item => <div key={item.id} className="translation-block">
      <strong>{withdrawalLabels[item.status]} · Version visée {item.public_version}</strong>
      <p>Motif de la demande · {item.reason}</p>
      {item.decision_reason && <p>Décision sur la version {item.decision_public_version} · {item.decision_reason}</p>}
    </div>)}
    {publication.published_version && (canDecide ? (pending ? <>
      <WithdrawalForm publication={publication} kind="withdrawal-accept" label="Accepter et archiver" requestId={pending.id} />
      <WithdrawalForm publication={publication} kind="withdrawal-refuse" label="Refuser la demande" requestId={pending.id} />
    </> : <WithdrawalForm publication={publication} kind="publication-withdraw" label="Retirer du site et archiver" />)
      : !pending && <><p>L’article restera en ligne jusqu’à la décision du Super Admin.</p>
        <WithdrawalForm publication={publication} kind="withdrawal-request" label="Demander le retrait" requestId={randomUUID()} /></>)}
    {canRequest && <Link href={`/redaction/publications/retraits?publication_id=${publication.id}&status=all`}>Historique des demandes de cet article</Link>}
  </section>
}
