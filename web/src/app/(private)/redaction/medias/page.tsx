import { has, protectedApi, type Media } from '@/lib/private-api'
import { requireMe } from '@/lib/workspace'
import { workspaceAction } from '../actions'
import { Empty, Notice, PageHead } from '../workspace-ui'

export default async function MediasPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const me = await requireMe()
  const media = await protectedApi<Media[]>('/media?limit=100')
  return <main><PageHead section="Édition / ressources" title="Médias" description="Téléversez des images avec leur crédit et leur licence, puis associez-les aux publications." /><Notice searchParams={searchParams} />
    {has(me, 'media.upload') && <section className="workspace-panel"><h2>Ajouter une image</h2><p className="fine-print">Fichier JPEG, PNG ou WebP non animé, 10 Mo et 20 millions de pixels maximum. Renseignez le titre, le crédit et la licence avant l’envoi.</p><form action={workspaceAction} className="stack-form"><input type="hidden" name="kind" value="media-upload" /><label>Fichier image<input name="file" type="file" accept="image/jpeg,image/png,image/webp" required /></label><label>Titre<input name="title" maxLength={200} required /></label><label>Crédit<input name="credit" maxLength={300} required /></label><label>Licence<input name="license" maxLength={200} required /></label><button className="primary-button">Téléverser l’image →</button></form></section>}
    <section className="workspace-panel"><h2>Bibliothèque</h2>{media.length ? media.map(item => <div className="workspace-row" key={item.id}><span><strong>{item.title}</strong><small>{item.credit} · {item.license}</small></span><span className="status-pill">{item.status}</span></div>) : <Empty>Aucun média pour le moment.</Empty>}</section>
  </main>
}
