import Link from 'next/link'
import { has, type Me, type Publication, type UserRecord } from '@/lib/private-api'
import { workspaceAction } from '../../actions'

const labels: Record<string, string> = {
  draft: 'Brouillon', submitted: 'À examiner', changes_requested: 'Corrections demandées', rejected: 'Refusée',
  approved: 'Approuvée', published: 'En ligne', withdrawn: 'Retirée',
}

export function LanguageWorkflows({ publication, me, users }: {
  publication: Publication; me: Me; users: UserRecord[]
}) {
  const originalLanguage = publication.original_language ?? publication.translations?.[0]?.language
  const original = publication.translation_workflows?.find(item => item.language === originalLanguage)
  const sourceVersion = original?.approved_version ?? original?.published_version ?? publication.published_version
  const sourceVersions = [...new Set([original?.approved_version, original?.published_version, publication.published_version].filter((version): version is number => typeof version === 'number'))]
  return <section className="workspace-panel"><h2>Validation et mise en ligne par langue</h2>
    <p>Chaque langue possède sa propre validation et sa propre version publique. La version source indiquée à un traducteur reste fixe.</p>
    {publication.translation_workflows?.map(workflow => <div className="translation-block" key={workflow.language}>
      <div className="translation-head"><span className="status-pill">{workflow.language.toUpperCase()}</span><strong>{labels[workflow.status] ?? workflow.status}</strong></div>
      <p>Source v{workflow.source_version ?? '—'} · validation v{workflow.approved_version ?? '—'} · en ligne v{workflow.published_version ?? '—'}</p>
      {workflow.source_version && sourceVersion && workflow.source_version !== sourceVersion && <p className="status-pill">Original modifié depuis la version source : traduction à réexaminer.</p>}
      {workflow.assigned_to && <p>Traducteur : {users.find(user => user.id === workflow.assigned_to)?.display_name ?? workflow.assigned_to}</p>}
      {workflow.assigned_to === me.id && <p><Link href={`/redaction/traductions/${publication.id}/${workflow.language}`}>Ouvrir ma traduction →</Link></p>}
      {workflow.language !== originalLanguage && <>
        {has(me, 'translations.assign') && sourceVersion && !['submitted', 'approved'].includes(workflow.status) && <form action={workspaceAction} className="stack-form">
          <input type="hidden" name="kind" value="translation-assign" /><input type="hidden" name="id" value={publication.id} /><input type="hidden" name="language" value={workflow.language} /><input type="hidden" name="version" value={publication.version} />
          <label>Version originale de référence<select name="source_version" defaultValue={workflow.source_version ?? sourceVersion} required>{sourceVersions.map(version => <option key={version} value={version}>Version {version}</option>)}</select></label>
          <label>Traducteur<select name="assigned_to" defaultValue={workflow.assigned_to ?? ''} required><option value="">Choisir</option>{users.filter(user => user.status === 'active' && user.roles.some(role => ['translator', 'editor'].includes(role))).map(user => <option key={user.id} value={user.id}>{user.display_name} · {user.email}</option>)}</select></label>
          <label>Consignes <small>(facultatif)</small><textarea name="instructions" defaultValue={workflow.instructions ?? ''} maxLength={2000} rows={2} /></label>
          <label>Échéance <small>(date, facultative)</small><input type="date" name="due_at" defaultValue={workflow.due_at?.slice(0, 10) ?? ''} /></label>
          <button className="secondary-button">Attribuer cette langue</button>
        </form>}
        {has(me, 'translations.review') && workflow.status === 'submitted' && <>
          <form action={workspaceAction}><input type="hidden" name="kind" value="translation-review-approve" /><input type="hidden" name="id" value={publication.id} /><input type="hidden" name="language" value={workflow.language} /><input type="hidden" name="version" value={publication.version} /><button className="primary-button">Approuver la traduction</button></form>
          <form action={workspaceAction} className="stack-form"><input type="hidden" name="kind" value="translation-review-changes" /><input type="hidden" name="id" value={publication.id} /><input type="hidden" name="language" value={workflow.language} /><input type="hidden" name="version" value={publication.version} /><label>Corrections demandées<textarea name="reason" required maxLength={2000} rows={2} /></label><button className="secondary-button">Demander des corrections</button></form>
          <form action={workspaceAction} className="stack-form"><input type="hidden" name="kind" value="translation-review-reject" /><input type="hidden" name="id" value={publication.id} /><input type="hidden" name="language" value={workflow.language} /><input type="hidden" name="version" value={publication.version} /><label>Motif du refus<textarea name="reason" required maxLength={2000} rows={2} /></label><button className="secondary-button">Refuser la traduction</button></form>
        </>}
        {has(me, 'super_admin.manage') && workflow.status === 'rejected' && <form action={workspaceAction} className="stack-form"><input type="hidden" name="kind" value="translation-reopen" /><input type="hidden" name="id" value={publication.id} /><input type="hidden" name="language" value={workflow.language} /><input type="hidden" name="version" value={publication.version} /><label>Motif de réouverture<textarea name="reason" required maxLength={2000} rows={2} /></label><button className="secondary-button">Rouvrir cette traduction</button></form>}
        {has(me, 'super_admin.manage') && has(me, 'publications.publish') && publication.published_version && workflow.status === 'approved' && <form action={workspaceAction} className="stack-form"><input type="hidden" name="kind" value="translation-publish" /><input type="hidden" name="id" value={publication.id} /><input type="hidden" name="language" value={workflow.language} /><input type="hidden" name="version" value={publication.version} /><p>Version approuvée v{workflow.approved_version}. La langue originale en ligne restera inchangée.</p><label><input type="checkbox" name="confirmation" value="yes" required /> Je confirme la mise en ligne de {workflow.language.toUpperCase()}.</label><button className="primary-button">Publier cette langue</button></form>}
        {has(me, 'super_admin.manage') && has(me, 'publications.withdraw') && workflow.published_version && <form action={workspaceAction} className="stack-form"><input type="hidden" name="kind" value="translation-withdraw" /><input type="hidden" name="id" value={publication.id} /><input type="hidden" name="language" value={workflow.language} /><input type="hidden" name="version" value={publication.version} /><label>Motif du retrait<textarea name="reason" required maxLength={2000} rows={2} /></label><label><input type="checkbox" name="confirmation" value="yes" required /> Je confirme le retrait de cette langue.</label><button className="secondary-button">Retirer {workflow.language.toUpperCase()}</button></form>}
      </>}
    </div>)}
  </section>
}
