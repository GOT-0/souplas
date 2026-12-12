import Link from 'next/link'

import { api, has, protectedApi, type Publication } from '@/lib/private-api'
import { requireMe } from '@/lib/workspace'
import { rubrics, taxonomyLabel } from '@/lib/taxonomy'
import { Empty, ListRow, Notice, PageHead } from '../workspace-ui'
import { PublicationViews } from './publication-views'

export default async function PublicationsPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const raw = await searchParams
  const one = (key: string) => { const value = raw[key]; return Array.isArray(value) ? value[0] : value }
  const filters = new URLSearchParams({ limit: '100' })
  for (const key of ['status', 'mine', 'live', 'geographic_scope', 'category', 'department_code', 'country_code', 'geography_needs_review']) if (one(key)) filters.set(key, one(key)!)
  const [me, publications, countries, departments] = await Promise.all([
    requireMe('/redaction/publications'),
    protectedApi<Publication[]>(`/editorial/publications?${filters}`),
    api<{ code: string; name: string }[]>('/publications/geography/countries'),
    api<{ code: string; name: string }[]>('/publications/geography/departments'),
  ])
  return <main><PageHead action={has(me, 'publications.write') ? <Link className="primary-button" href="/redaction/publications/nouvelle">Nouvel article</Link> : undefined} section="Édition / articles" title="Publications" description="Préparez les traductions, soumettez à la validation et suivez la mise en ligne." />
    <Notice searchParams={searchParams} />
    <PublicationViews me={me} />
    {has(me, 'homepage.manage') && <p><Link className="secondary-button" href="/redaction/publications/une">Gérer la une</Link></p>}
    <nav aria-label="Suivi éditorial"><Link className="secondary-button" href="/redaction/publications">Tous les articles</Link> <Link className="secondary-button" href="/redaction/publications?status=withdrawn">Archives</Link> {has(me, 'publications.request_withdrawal') && <Link className="secondary-button" href="/redaction/publications/retraits">Demandes de retrait</Link>}</nav>
    <section className="workspace-panel"><h2>Filtrer les publications</h2><form className="admin-filter-grid" method="get">{one('status') && <input type="hidden" name="status" value={one('status')} />}<label>Périmètre<select name="geographic_scope" defaultValue={one('geographic_scope') ?? ''}><option value="">Tous</option><option value="regional">Régional</option><option value="national">National</option><option value="international">International</option></select></label><label>Rubrique<select name="category" defaultValue={one('category') ?? ''}><option value="">Toutes</option>{rubrics.map(code => <option key={code} value={code}>{taxonomyLabel('fr', code)}</option>)}</select></label><label>Département<select name="department_code" defaultValue={one('department_code') ?? ''}><option value="">Tous</option>{departments.map(item => <option key={item.code} value={item.code}>{item.name}</option>)}</select></label><label>Pays<select name="country_code" defaultValue={one('country_code') ?? ''}><option value="">Tous</option>{countries.map(item => <option key={item.code} value={item.code}>{item.name}</option>)}</select></label><label>Correction géographique<select name="geography_needs_review" defaultValue={one('geography_needs_review') ?? ''}><option value="">Tous</option><option value="true">À corriger</option><option value="false">Vérifiés</option></select></label><button className="secondary-button">Filtrer</button></form></section><section className="workspace-panel"><h2>{one('status') === 'withdrawn' ? 'Articles archivés' : 'Articles en cours'}</h2>{publications.length ? publications.map(item => <ListRow key={item.id} href={`/redaction/publications/${item.id}`} title={item.title} meta={`${item.geography_needs_review ? 'Géographie à corriger · ' : ''}${item.geographic_scope ?? 'Sans périmètre'} · ${item.department_code ?? item.country_code ?? 'À préciser'} · ${item.category ? taxonomyLabel('fr', item.category) : 'Rubrique à corriger'} · ${item.languages.join(' · ').toUpperCase()}`} status={item.status} />) : <Empty>Aucune publication pour ces filtres.</Empty>}</section></main>
}
