import Link from 'next/link'

import { has, protectedApi, type Publication } from '@/lib/private-api'
import { searchPublications } from '@/lib/publications'
import { requireMe } from '@/lib/workspace'
import { workspaceAction } from '../../actions'
import { Notice, PageHead } from '../../workspace-ui'

type Selection = { version: number; publication_ids: string[] }

export default async function HomepageSelectionPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const params = await searchParams
  const search = typeof params.q === 'string' ? params.q.trim().slice(0, 120) : ''
  const me = await requireMe('/redaction/publications/une')
  if (!has(me, 'homepage.manage')) return <main><PageHead section="Édition" title="Accès refusé" description="Vous ne disposez pas du droit de gérer la une." /></main>
  const selection = await protectedApi<Selection>('/editorial/homepage-selection')
  const [chosen, results] = await Promise.all([
    Promise.all(selection.publication_ids.map(id => protectedApi<Publication>(`/editorial/publications/${id}`))),
    search ? Promise.all((['fr', 'ht', 'en'] as const).map(language => searchPublications(language, 0, { query: search, limit: 100 }))) : Promise.resolve([]),
  ])
  const found = new Map<string, { id: string; title: string; language: string }>()
  for (const page of results) for (const item of page.items) if (!found.has(item.id)) found.set(item.id, item)
  const hidden = (kind: string, id?: string) => <><input type="hidden" name="kind" value={kind} /><input type="hidden" name="version" value={selection.version} />{id ? <input type="hidden" name="publication_id" value={id} /> : null}</>
  return <main>
    <PageHead section="Édition / articles" title="Gérer la une" description="Choisissez jusqu’à trois titres, communs aux trois éditions. Une langue sans titre choisi disponible affiche ses articles récents." />
    <Notice searchParams={searchParams} />
    <p><Link href="/redaction/publications">← Publications</Link></p>
    <section className="workspace-panel"><h2>Titres choisis</h2>
      {chosen.length ? <ol>{chosen.map((item, index) => <li key={item.id}><Link href={`/redaction/publications/${item.id}`}>{item.title}</Link> <span>· position {index + 1}</span>
        {index > 0 ? <form action={workspaceAction}>{hidden('homepage-up', item.id)}<button className="secondary-button">Monter</button></form> : null}
        {index < chosen.length - 1 ? <form action={workspaceAction}>{hidden('homepage-down', item.id)}<button className="secondary-button">Descendre</button></form> : null}
        <form action={workspaceAction}>{hidden('homepage-remove', item.id)}<button className="secondary-button">Retirer</button></form>
      </li>)}</ol> : <p>Mode automatique : les articles récents occupent la une.</p>}
      {chosen.length ? <form action={workspaceAction}>{hidden('homepage-reset')}<button className="secondary-button">Revenir au mode automatique</button></form> : null}
    </section>
    <section className="workspace-panel"><h2>Rechercher un article</h2>
      <form method="get"><label>Titre <input name="q" defaultValue={search} maxLength={120} /></label> <button className="secondary-button">Rechercher</button></form>
      {search ? found.size ? <ul>{[...found.values()].filter(item => !selection.publication_ids.includes(item.id)).map(item => <li key={item.id}>{item.title} ({item.language.toUpperCase()}) <form action={workspaceAction}>{hidden('homepage-add', item.id)}<button className="secondary-button" disabled={chosen.length >= 3}>Ajouter</button></form></li>)}</ul> : <p>Aucun article public trouvé.</p> : null}
    </section>
  </main>
}
