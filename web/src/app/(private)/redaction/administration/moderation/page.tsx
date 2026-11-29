import { redirect } from 'next/navigation'
import { has, protectedApi, type CommentRecord, type CommunityReport } from '@/lib/private-api'
import { requireMe } from '@/lib/workspace'
import { workspaceAction } from '../../actions'
import { Back, Empty, Notice, PageHead } from '../../workspace-ui'

function ModerationForm({ comment, decision }: { comment: CommentRecord; decision: 'approve' | 'hide' | 'delete' }) {
  return <form action={workspaceAction} className="stack-form">
    <input type="hidden" name="kind" value="comment-moderate" />
    <input type="hidden" name="id" value={comment.id} />
    <input type="hidden" name="version" value={comment.version} />
    <input type="hidden" name="decision" value={decision} />
    {decision !== 'approve' ? <label>Motif<input name="reason" maxLength={2000} required /></label> : null}
    <button className={decision === 'approve' ? 'primary-button' : 'secondary-button'}>{decision === 'approve' ? 'Approuver' : decision === 'hide' ? 'Masquer' : 'Supprimer'}</button>
  </form>
}

export default async function ModerationPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const me = await requireMe()
  if (!has(me, 'comments.moderate')) redirect('/redaction/administration')
  const [published, pending, reports] = await Promise.all([
    protectedApi<CommentRecord[]>('/community/moderation/comments?status=approved&limit=100'),
    protectedApi<CommentRecord[]>('/community/moderation/comments?status=pending&limit=100'),
    protectedApi<CommunityReport[]>('/community/moderation/reports?status=open&limit=100'),
  ])
  return <main><Back href="/redaction/administration">Administration</Back><PageHead section="Communauté" title="Modération" description="Les commentaires paraissent immédiatement. Masquez ou supprimez les contenus inappropriés et traitez les signalements." /><Notice searchParams={searchParams} />
    <section className="workspace-panel"><h2>Signalements ouverts ({reports.length})</h2>{reports.length ? <div className="admin-queue">{reports.map(report => <article key={report.id} className="admin-item"><div><p className="admin-meta">{report.category} · commentaire {report.comment_id}</p><p className="long-text">{report.reason}</p></div><form action={workspaceAction} className="stack-form admin-actions"><input type="hidden" name="kind" value="report-resolve" /><input type="hidden" name="id" value={report.id} /><input type="hidden" name="version" value={report.version} /><input type="hidden" name="comment_version" value={report.comment_version} /><label>Décision<select name="decision"><option value="resolve">Résoudre</option><option value="dismiss">Classer sans suite</option></select></label><label className="checkbox-label"><input type="checkbox" name="hide_comment" /> Masquer le commentaire signalé</label><label>Motif de la décision<input name="reason" maxLength={2000} required /></label><button className="secondary-button">Enregistrer</button></form></article>)}</div> : <Empty>Aucun signalement ouvert.</Empty>}</section>
    <section className="workspace-panel"><h2>Commentaires publiés ({published.length})</h2>{published.length ? <div className="admin-queue">{published.map(comment => <article key={comment.id} className="admin-item"><div><p className="admin-meta">{comment.author_display_name} · {comment.language} · version {comment.version}</p><p className="long-text">{comment.body}</p><small>Publication : {comment.publication_id}</small></div><div className="admin-actions"><ModerationForm comment={comment} decision="hide" /><ModerationForm comment={comment} decision="delete" /></div></article>)}</div> : <Empty>Aucun commentaire publié.</Empty>}</section>
    {pending.length ? <section className="workspace-panel"><h2>Anciens commentaires en attente ({pending.length})</h2><div className="admin-queue">{pending.map(comment => <article key={comment.id} className="admin-item"><p className="long-text">{comment.body}</p><ModerationForm comment={comment} decision="approve" /></article>)}</div></section> : null}
  </main>
}
