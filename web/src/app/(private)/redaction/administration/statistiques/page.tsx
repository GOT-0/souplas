import Link from 'next/link'
import { redirect } from 'next/navigation'

import { has, protectedApi, type AdvertisementStatistic, type ArticleStatistic, type Overview } from '@/lib/private-api'
import { requireMe } from '@/lib/workspace'
import { Back, Empty, PageHead } from '../../workspace-ui'

type Query = Record<string, string | string[] | undefined>
const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
function one(value: string | string[] | undefined): string { return typeof value === 'string' ? value : '' }
function count(items: Record<string, number>): number { return Object.values(items).reduce((sum, value) => sum + value, 0) }
function validDate(value: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false
  const parsed = new Date(`${value}T12:00:00Z`)
  return !Number.isNaN(parsed.getTime()) && parsed.toISOString().slice(0, 10) === value
}

export default async function StatisticsPage({ searchParams }: { searchParams: Promise<Query> }) {
  const me = await requireMe()
  if (!has(me, 'analytics.read')) redirect('/redaction/administration')
  const query = await searchParams
  const kind = one(query.kind) === 'advertisements' ? 'advertisements' : 'publications'
  const language = ['fr', 'ht', 'en'].includes(one(query.language)) ? one(query.language) : ''
  const start = one(query.start)
  const end = one(query.end)
  const identifier = one(query.identifier)
  const page = /^[1-9][0-9]{0,3}$/.test(one(query.page)) ? Number(one(query.page)) : 1
  const invalidDates = Boolean(start || end) && (!validDate(start) || !validDate(end) || end < start || (Date.parse(end) - Date.parse(start)) / 86400000 > 89)
  const invalidIdentifier = Boolean(identifier) && !uuid.test(identifier)
  const filters = new URLSearchParams({ kind })
  if (language) filters.set('language', language)
  if (start && end && !invalidDates) { filters.set('start', start); filters.set('end', end) }
  if (identifier && !invalidIdentifier) filters.set('identifier', identifier)
  const listQuery = new URLSearchParams(filters)
  listQuery.delete('kind')
  listQuery.set('limit', '20')
  listQuery.set('offset', String((page - 1) * 20))
  const [overview, rows] = await Promise.all([
    protectedApi<Overview>('/analytics/overview'),
    invalidDates || invalidIdentifier ? Promise.resolve([]) : kind === 'publications' ? protectedApi<ArticleStatistic[]>(`/analytics/publications?${listQuery}`) : protectedApi<AdvertisementStatistic[]>(`/analytics/advertisements?${listQuery}`),
  ])
  function pageLink(number: number): string {
    const params = new URLSearchParams(filters)
    if (number > 1) params.set('page', String(number))
    return `/redaction/administration/statistiques?${params}`
  }
  return <main>
    <Back href="/redaction/administration">Administration</Back>
    <PageHead section="Pilotage" title="Statistiques" description="Mesures déclarées par le navigateur, regroupées par jour et version. Elles ne représentent pas des visiteurs uniques." />
    <section className="admin-stats" aria-label="Vue d’ensemble"><div><strong>{count(overview.users)}</strong><span>Comptes</span></div><div><strong>{count(overview.publications)}</strong><span>Publications</span></div><div><strong>{count(overview.subscribers)}</strong><span>Abonnements</span></div><div><strong>{count(overview.advertisements)}</strong><span>Annonces</span></div></section>
    <form method="get" className="subscription-filters" aria-label="Filtrer les statistiques">
      <label>Mesure<select name="kind" defaultValue={kind}><option value="publications">Vues d’articles</option><option value="advertisements">Annonces</option></select></label>
      <label>Du<input name="start" type="date" defaultValue={validDate(start) ? start : ''} /></label>
      <label>Au<input name="end" type="date" defaultValue={validDate(end) ? end : ''} /></label>
      <label>Langue<select name="language" defaultValue={language}><option value="">Toutes</option><option value="fr">Français</option><option value="ht">Kreyòl</option><option value="en">English</option></select></label>
      <label>Identifiant<input name="identifier" defaultValue={identifier} placeholder="UUID facultatif" /></label>
      <button className="secondary-button">Filtrer</button><Link href="/redaction/administration/statistiques">Effacer</Link>
    </form>
    {invalidDates ? <p className="form-notice form-notice--error" role="alert">Indiquez deux dates valides dans une période de 90 jours maximum.</p> : null}
    {invalidIdentifier ? <p className="form-notice form-notice--error" role="alert">L’identifiant doit être un UUID valide.</p> : null}
    <section className="workspace-panel"><h2>{kind === 'publications' ? 'Vues d’articles' : 'Impressions et clics'}</h2>
      {rows.length ? <div className="statistics-table-wrap"><table className="statistics-table"><thead><tr><th scope="col">Jour</th><th scope="col">Contenu</th><th scope="col">Langue</th><th scope="col">Version</th><th scope="col">{kind === 'publications' ? 'Vues' : 'Impressions'}</th>{kind === 'advertisements' ? <th scope="col">Clics</th> : null}</tr></thead><tbody>{kind === 'publications' ? (rows as ArticleStatistic[]).map(row => <tr key={`${row.day}-${row.publication_id}-${row.language}-${row.source_version}`}><td>{row.day}</td><td><code title={row.publication_id}>{row.publication_id.slice(0, 8)}</code></td><td>{row.language.toUpperCase()}</td><td>{row.source_version}</td><td>{row.views}</td></tr>) : (rows as AdvertisementStatistic[]).map(row => <tr key={`${row.day}-${row.advertisement_id}-${row.language}-${row.source_version}`}><td>{row.day}</td><td>{has(me, 'advertising.read') ? <Link href={`/redaction/publicite/${row.advertisement_id}`} title={row.advertisement_id}>{row.advertisement_id.slice(0, 8)}</Link> : <code title={row.advertisement_id}>{row.advertisement_id.slice(0, 8)}</code>}</td><td>{row.language.toUpperCase()}</td><td>{row.source_version}</td><td>{row.impressions}</td><td>{row.clicks}</td></tr>)}</tbody></table></div> : <Empty>Aucune mesure pour cette sélection.</Empty>}
      <nav className="reader-pagination" aria-label="Pages des statistiques">{page > 1 ? <Link href={pageLink(page - 1)}>← Précédent</Link> : <span />}{rows.length === 20 ? <Link href={pageLink(page + 1)}>Suivant →</Link> : null}</nav>
    </section>
  </main>
}
