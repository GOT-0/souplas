import Link from 'next/link'
import { redirect } from 'next/navigation'

import { has, protectedApi } from '@/lib/private-api'
import { requireMe } from '@/lib/workspace'
import { logout } from '../actions'
import { deleteOwnComment, editOwnComment } from './actions'

type OwnComment = { id: string; parent_id: string | null; language: string; body: string; status: string; version: number; moderation_reason: string | null; created_at: string }
type OwnReport = { id: string; category: string; reason: string; status: string; created_at: string }
type Props = { searchParams: Promise<{ page?: string; reportPage?: string; result?: string }> }

const statuses: Record<string, string> = { pending: 'En attente de modération', approved: 'Publié', rejected: 'Refusé', hidden: 'Masqué', deleted: 'Retiré' }
const results: Record<string, string> = { updated: 'Commentaire modifié et renvoyé en modération.', deleted: 'Commentaire retiré.', invalid: 'Vérifiez les champs et réessayez.', stale: 'Ce commentaire a changé. Rechargez la page.', forbidden: 'Action non autorisée.', limited: 'Trop de demandes. Réessayez plus tard.', unavailable: 'Service momentanément indisponible.' }

export default async function OwnCommentsPage({ searchParams }: Props) {
  const me = await requireMe('/compte/commentaires')
  if (!has(me, 'comments.read_own')) redirect('/compte/acces')
  const { page: rawPage, reportPage: rawReportPage, result } = await searchParams
  const page = /^(?:[1-9][0-9]{0,3})$/.test(rawPage ?? '') ? Number(rawPage) : 1
  const reportPage = /^(?:[1-9][0-9]{0,3})$/.test(rawReportPage ?? '') ? Number(rawReportPage) : 1
  const [comments, reports] = await Promise.all([
    protectedApi<OwnComment[]>(`/community/comments/me?limit=20&offset=${(page - 1) * 20}`, {}, '/compte/commentaires'),
    has(me, 'comments.report') ? protectedApi<OwnReport[]>(`/community/reports/me?limit=20&offset=${(reportPage - 1) * 20}`, {}, '/compte/commentaires') : Promise.resolve([]),
  ])
  return <main className="reader-account">
    <p className="eyebrow">Votre espace lecteur</p>
    <h1>Mes commentaires</h1>
    <p>Retrouvez vos messages et leur état. Toute modification repasse par la modération avant publication.</p>
    <nav className="account-links" aria-label="Compte lecteur"><Link href="/fr">Lire SouPlas</Link><form action={logout.bind(null, me.preferred_language ?? 'fr')}><button className="text-button">Se déconnecter</button></form></nav>
    {result && result in results ? <p className={result === 'updated' || result === 'deleted' ? 'form-notice' : 'form-notice form-notice--error'} role={result === 'updated' || result === 'deleted' ? 'status' : 'alert'}>{results[result]}</p> : null}
    <section className="workspace-panel" aria-labelledby="own-comments-title">
      <h2 id="own-comments-title">Commentaires</h2>
      {comments.length ? <ol className="reader-comment-list">{comments.map(comment => <li key={comment.id}>
        <p className="admin-meta">{comment.language.toUpperCase()} · {comment.parent_id ? 'Réponse' : 'Commentaire'} · {new Date(comment.created_at).toLocaleDateString('fr-FR')}</p>
        <p><span className="status-pill">{statuses[comment.status] ?? comment.status}</span></p>
        <p className="long-text">{comment.body}</p>
        {comment.moderation_reason ? <p className="admin-meta">Motif de modération : {comment.moderation_reason}</p> : null}
        {comment.status !== 'deleted' ? <div className="reader-comment-actions">
          {has(me, 'comments.update_own') ? <details><summary>Modifier</summary><form action={editOwnComment} className="stack-form"><input type="hidden" name="id" value={comment.id} /><input type="hidden" name="version" value={comment.version} /><label>Texte<textarea name="body" defaultValue={comment.body} minLength={1} maxLength={5000} rows={4} required /></label><button className="secondary-button">Enregistrer pour modération</button></form></details> : null}
          {has(me, 'comments.delete_own') ? <form action={deleteOwnComment}><input type="hidden" name="id" value={comment.id} /><input type="hidden" name="version" value={comment.version} /><button className="text-button">Retirer ce commentaire</button></form> : null}
        </div> : null}
      </li>)}</ol> : <p>Aucun commentaire pour cette page.</p>}
      <div className="reader-pagination">{page > 1 ? <Link href={`/compte/commentaires?page=${page - 1}&reportPage=${reportPage}`}>← Précédent</Link> : null}{comments.length === 20 ? <Link href={`/compte/commentaires?page=${page + 1}&reportPage=${reportPage}`}>Suivant →</Link> : null}</div>
    </section>
    {has(me, 'comments.report') ? <section className="workspace-panel" aria-labelledby="own-reports-title"><h2 id="own-reports-title">Mes signalements</h2>{reports.length ? <ol className="reader-comment-list">{reports.map(report => <li key={report.id}><p><span className="status-pill">{report.status === 'open' ? 'Ouvert' : report.status === 'resolved' ? 'Résolu' : 'Classé'}</span> · {report.category}</p><p>{report.reason}</p></li>)}</ol> : <p>Aucun signalement pour cette page.</p>}<div className="reader-pagination">{reportPage > 1 ? <Link href={`/compte/commentaires?page=${page}&reportPage=${reportPage - 1}`}>← Précédent</Link> : null}{reports.length === 20 ? <Link href={`/compte/commentaires?page=${page}&reportPage=${reportPage + 1}`}>Suivant →</Link> : null}</div></section> : null}
  </main>
}
