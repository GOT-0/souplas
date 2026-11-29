import { notFound } from 'next/navigation'
import { ApiError, has, protectedApi, type Proposal } from '@/lib/private-api'
import { requireMe } from '@/lib/workspace'
import { workspaceAction } from '../../actions'
import { Back, Notice, PageHead } from '../../workspace-ui'

export default async function ProposalPage({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const { id } = await params
  const me = await requireMe()
  let proposal: Proposal
  try { proposal = await protectedApi<Proposal>(`/reporting/proposals/${encodeURIComponent(id)}`) }
  catch (error) { if (error instanceof ApiError && error.status === 404) notFound(); throw error }
  const ownSubmittedProposal = proposal.status === 'submitted' && proposal.author_id === me.id && !has(me, 'super_admin.manage')
  const canDecide = proposal.status === 'submitted' && has(me, 'reporting.manage') && (proposal.author_id !== me.id || has(me, 'super_admin.manage'))
  const reporters = canDecide
    ? await protectedApi<{ user_id: string; display_name: string }[]>('/reporting/reporters?limit=100') : []
  return <main><Back href="/redaction/propositions">Propositions</Back><PageHead section={`Sujet / ${proposal.status}`} title={proposal.title} description={proposal.location || 'Lieu non précisé'} /><Notice searchParams={searchParams} />
    <section className="workspace-panel"><h2>Résumé</h2><p className="long-text">{proposal.summary}</p><p className="fine-print">Version {proposal.version}</p></section>
    {['draft', 'rejected'].includes(proposal.status) && proposal.author_id === me.id && has(me, 'reporting.propose') && <section className="workspace-panel"><h2>Préparer le sujet</h2><form action={workspaceAction} className="stack-form"><input type="hidden" name="kind" value="proposal-save" /><input type="hidden" name="id" value={id} /><input type="hidden" name="version" value={proposal.version} /><label>Titre<input name="title" defaultValue={proposal.title} required /></label><label>Résumé<textarea name="summary" rows={6} defaultValue={proposal.summary} required /></label><label>Lieu<input name="location" defaultValue={proposal.location || ''} /></label><button className="secondary-button">Enregistrer les modifications</button></form><form action={workspaceAction} className="separated-form"><input type="hidden" name="kind" value="proposal-submit" /><input type="hidden" name="id" value={id} /><input type="hidden" name="version" value={proposal.version} /><button className="primary-button">Soumettre la proposition →</button></form></section>}
    {ownSubmittedProposal && <section className="workspace-panel"><h2>Validation indépendante</h2><p>Vous avez soumis ce sujet. Une autre personne autorisée doit l’accepter et l’attribuer à un reporter.</p></section>}
    {canDecide && <section className="workspace-panel"><h2>Décision</h2><p>Acceptez le sujet et attribuez-le à un reporter, ou refusez-le avec un motif.</p><form action={workspaceAction} className="stack-form"><input type="hidden" name="kind" value="proposal-accept" /><input type="hidden" name="id" value={id} /><input type="hidden" name="version" value={proposal.version} /><label>Reporter<select name="reporter_id" required><option value="">Choisir</option>{reporters.map(reporter => <option key={reporter.user_id} value={reporter.user_id}>{reporter.display_name}</option>)}</select></label><button className="primary-button">Accepter le sujet →</button></form><form action={workspaceAction} className="stack-form separated-form"><input type="hidden" name="kind" value="proposal-reject" /><input type="hidden" name="id" value={id} /><input type="hidden" name="version" value={proposal.version} /><label>Motif du refus<textarea name="reason" rows={2} required /></label><button className="secondary-button">Refuser le sujet</button></form></section>}
    {proposal.status === 'accepted' && has(me, 'reporting.write_own') && <section className="workspace-panel"><h2>Créer le rapport</h2><form action={workspaceAction} className="stack-form"><input type="hidden" name="kind" value="report-create" /><input type="hidden" name="proposal_id" value={id} /><label>Titre<input name="title" defaultValue={proposal.title} required /></label><label>Langue<select name="language"><option value="fr">Français</option><option value="ht">Kreyòl</option><option value="en">English</option></select></label><label>Texte<textarea name="body" rows={10} required /></label><label>Sources <small>(une par ligne : titre | URL | note)</small><textarea name="sources" rows={3} required /></label><button className="primary-button">Créer le rapport →</button></form></section>}
  </main>
}
