import Link from 'next/link'
import { redirect } from 'next/navigation'

import { has, protectedApi, type AdvertisementStatistic, type ArticleStatistic, type Overview, type SiteAudience, type ArticleAudience, type AudienceArticleOption, type AudienceDay, type AudienceCount } from '@/lib/private-api'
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
const pageTypeLabels: Record<string, string> = { article: 'Articles', home: 'Accueil', articles: 'Liste des articles', rubric: 'Rubriques', scope: 'Actualités', theme: 'Thèmes', theme_section: 'Sections de thèmes', institutional: 'Informations', comments: 'Commentaires' }

function DailyChart({ days }: { days: AudienceDay[] }) {
  const max = Math.max(1, ...days.map(item => item.views))
  return <div className="audience-chart" role="img" aria-label="Vues quotidiennes"><div className="audience-chart__bars">{days.map(item => <div key={item.day} className="audience-chart__day" title={`${item.day} : ${item.views} vues`}><span className="audience-chart__bar" style={{ height: `${Math.max(2, item.views / max * 100)}%` }} /><small>{item.day.slice(5)}</small></div>)}</div></div>
}
function Breakdown({ title, rows, pageTypes = false }: { title: string; rows: AudienceCount[]; pageTypes?: boolean }) {
  return <div><h3>{title}</h3>{rows.length ? <ul className="audience-breakdown">{rows.map(row => <li key={row.name}><span>{pageTypes ? pageTypeLabels[row.name] ?? row.name : row.name}</span><strong>{row.views}</strong></li>)}</ul> : <p>Aucune vue sur cette période.</p>}</div>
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
  const titleQuery = one(query.q).trim().slice(0, 100)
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
  const audienceQuery = new URLSearchParams()
  if (language) audienceQuery.set('language', language)
  if (start && end && !invalidDates) { audienceQuery.set('start', start); audienceQuery.set('end', end) }
  const [overview, rows, siteAudience, articleAudience, matches] = await Promise.all([
    protectedApi<Overview>('/analytics/overview'),
    invalidDates || invalidIdentifier ? Promise.resolve([]) : kind === 'publications' ? protectedApi<ArticleStatistic[]>(`/analytics/publications?${listQuery}`) : protectedApi<AdvertisementStatistic[]>(`/analytics/advertisements?${listQuery}`),
    invalidDates ? Promise.resolve(null) : protectedApi<SiteAudience>(`/analytics/audience/site?${audienceQuery}`),
    invalidDates || invalidIdentifier || !identifier || kind !== 'publications' ? Promise.resolve(null) : protectedApi<ArticleAudience>(`/analytics/audience/publications/${identifier}?${audienceQuery}`),
    titleQuery ? protectedApi<AudienceArticleOption[]>(`/analytics/audience/search?q=${encodeURIComponent(titleQuery)}`) : Promise.resolve([]),
  ])
  function pageLink(number: number): string {
    const params = new URLSearchParams(filters)
    if (number > 1) params.set('page', String(number))
    return `/redaction/administration/statistiques?${params}`
  }
  function articleLink(id: string): string {
    const params = new URLSearchParams(audienceQuery)
    params.set('kind', 'publications')
    params.set('identifier', id)
    return `/redaction/administration/statistiques?${params}`
  }
  return <main>
    <Back href="/redaction/administration">Administration</Back>
    <PageHead section="Pilotage" title="Statistiques" description="Mesures déclarées par le navigateur, regroupées par jour et version. Elles ne représentent pas des visiteurs uniques." />
    <section className="admin-stats" aria-label="Vue d’ensemble"><div><strong>{count(overview.users)}</strong><span>Comptes</span></div><div><strong>{count(overview.publications)}</strong><span>Publications</span></div><div><strong>{count(overview.subscribers)}</strong><span>Abonnements</span></div><div><strong>{count(overview.advertisements)}</strong><span>Annonces</span></div></section>
    {siteAudience && <section className="workspace-panel" aria-labelledby="site-audience-title"><h2 id="site-audience-title">Audience du site</h2><p className="admin-meta">Du {siteAudience.start} au {siteAudience.end} · vues de pages, pas visiteurs uniques.</p>
      <div className="admin-stats"><div><strong>{siteAudience.total_views}</strong><span>Pages publiques vues</span></div><div><strong>{siteAudience.article_views}</strong><span>Articles</span></div><div><strong>{siteAudience.other_page_views}</strong><span>Autres pages</span></div><div><strong>{siteAudience.previous_total_views === null ? '—' : siteAudience.previous_total_views}</strong><span>Période précédente</span></div></div>
      {siteAudience.previous_total_views !== null && <p className="admin-meta">Écart avec la période précédente : {siteAudience.total_views - siteAudience.previous_total_views >= 0 ? '+' : ''}{siteAudience.total_views - siteAudience.previous_total_views} vues{siteAudience.previous_total_views > 0 ? ` (${Math.round((siteAudience.total_views - siteAudience.previous_total_views) / siteAudience.previous_total_views * 100)} %)` : ''}.</p>}
      {!siteAudience.page_coverage_complete && <p className="form-notice">Les autres pages sont mesurées depuis le {siteAudience.page_measurement_started}. Cette période n’est couverte qu’en partie ; les vues d’articles antérieures restent affichées.</p>}
      <DailyChart days={siteAudience.daily} /><div className="audience-grids"><Breakdown title="Par langue" rows={siteAudience.by_language} /><Breakdown title="Par type de page" rows={siteAudience.by_page_type} pageTypes /></div>
      <h3>Articles les plus lus</h3>{siteAudience.top_articles.length ? <ol className="audience-top">{siteAudience.top_articles.map(item => <li key={item.publication_id}><Link href={articleLink(item.publication_id)}>{item.title}</Link><strong>{item.views}</strong></li>)}</ol> : <Empty>Aucune vue d’article sur cette période.</Empty>}
    </section>}
    <form method="get" className="subscription-filters" aria-label="Filtrer les statistiques">
      <label>Mesure<select name="kind" defaultValue={kind}><option value="publications">Vues d’articles</option><option value="advertisements">Annonces</option></select></label>
      <label>Du<input name="start" type="date" defaultValue={validDate(start) ? start : ''} /></label>
      <label>Au<input name="end" type="date" defaultValue={validDate(end) ? end : ''} /></label>
      <label>Langue<select name="language" defaultValue={language}><option value="">Toutes</option><option value="fr">Français</option><option value="ht">Kreyòl</option><option value="en">English</option></select></label>
      <label>Identifiant<input name="identifier" defaultValue={identifier} placeholder="UUID facultatif" /></label>
      <label>Rechercher un article<input name="q" defaultValue={titleQuery} placeholder="Titre" /></label>
      <button className="secondary-button">Filtrer</button><Link href="/redaction/administration/statistiques">Effacer</Link>
    </form>
    {invalidDates ? <p className="form-notice form-notice--error" role="alert">Indiquez deux dates valides dans une période de 90 jours maximum.</p> : null}
    {invalidIdentifier ? <p className="form-notice form-notice--error" role="alert">L’identifiant doit être un UUID valide.</p> : null}
    {matches.length > 0 && <section className="workspace-panel"><h2>Articles trouvés</h2><ul className="audience-top">{matches.map(item => <li key={item.publication_id}><Link href={articleLink(item.publication_id)}>{item.title}</Link></li>)}</ul></section>}
    {articleAudience && <section className="workspace-panel" aria-labelledby="article-audience-title"><h2 id="article-audience-title">Audience : {articleAudience.title}</h2><p><strong>{articleAudience.total_views}</strong> vues sur la période</p><DailyChart days={articleAudience.daily} /><div className="audience-grids"><Breakdown title="Par langue" rows={articleAudience.by_language} /><Breakdown title="Par version publiée" rows={articleAudience.by_version} /></div><p>{articleAudience.active_likes} mentions J’aime actives sur l’article · {articleAudience.public_comments} commentaires publics{language ? ` en ${language.toUpperCase()}` : ' toutes langues confondues'}. Ces deux compteurs sont actuels et ne sont pas limités à la période des vues.</p></section>}
    <section className="workspace-panel"><h2>{kind === 'publications' ? 'Vues d’articles' : 'Impressions et clics'}</h2>
      {rows.length ? <div className="statistics-table-wrap"><table className="statistics-table"><thead><tr><th scope="col">Jour</th><th scope="col">Contenu</th><th scope="col">Langue</th><th scope="col">Version</th><th scope="col">{kind === 'publications' ? 'Vues' : 'Impressions'}</th>{kind === 'advertisements' ? <th scope="col">Clics</th> : null}</tr></thead><tbody>{kind === 'publications' ? (rows as ArticleStatistic[]).map(row => <tr key={`${row.day}-${row.publication_id}-${row.language}-${row.source_version}`}><td>{row.day}</td><td><code title={row.publication_id}>{row.publication_id.slice(0, 8)}</code></td><td>{row.language.toUpperCase()}</td><td>{row.source_version}</td><td>{row.views}</td></tr>) : (rows as AdvertisementStatistic[]).map(row => <tr key={`${row.day}-${row.advertisement_id}-${row.language}-${row.source_version}`}><td>{row.day}</td><td>{has(me, 'advertising.read') ? <Link href={`/redaction/publicite/${row.advertisement_id}`} title={row.advertisement_id}>{row.advertisement_id.slice(0, 8)}</Link> : <code title={row.advertisement_id}>{row.advertisement_id.slice(0, 8)}</code>}</td><td>{row.language.toUpperCase()}</td><td>{row.source_version}</td><td>{row.impressions}</td><td>{row.clicks}</td></tr>)}</tbody></table></div> : <Empty>Aucune mesure pour cette sélection.</Empty>}
      <nav className="reader-pagination" aria-label="Pages des statistiques">{page > 1 ? <Link href={pageLink(page - 1)}>← Précédent</Link> : <span />}{rows.length === 20 ? <Link href={pageLink(page + 1)}>Suivant →</Link> : null}</nav>
    </section>
  </main>
}
