import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { randomBytes } from 'node:crypto'
import { existsSync } from 'node:fs'
import { createServer } from 'node:http'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'
import { chromium } from 'playwright'

const root = process.cwd()
const editorId = '00000000-0000-4000-8000-000000000021'
const adminId = '00000000-0000-4000-8000-000000000022'
const campaignId = '00000000-0000-4000-8000-000000000023'
const articleId = '00000000-0000-4000-8000-000000000024'
const now = '2026-11-21T12:00:00Z'
let campaign = null
let writes = 0
const events = []
const measurements = []
const headers = { 'content-type': 'application/json', 'access-control-allow-origin': '*', 'access-control-allow-methods': 'GET,POST,PUT,OPTIONS', 'access-control-allow-headers': 'content-type,authorization' }
const json = (res, status, body) => { res.writeHead(status, headers); res.end(JSON.stringify(body)) }
const mock = createServer(async (req, res) => {
  if (req.method === 'OPTIONS') { res.writeHead(204, headers); return res.end() }
  const url = new URL(req.url ?? '/', 'http://localhost')
  const chunks = []
  for await (const chunk of req) chunks.push(chunk)
  const body = chunks.length ? JSON.parse(Buffer.concat(chunks).toString()) : {}
  const editor = req.headers.authorization === 'Bearer editor-access'
  const admin = req.headers.authorization === 'Bearer admin-access'
  if (url.pathname === '/api/v1/auth/login') return json(res, 200, { access_token: body.email === 'editor@example.test' ? 'editor-access' : 'admin-access', refresh_token: 'refresh', expires_in: 900, mfa_required: false })
  if (url.pathname === '/api/v1/auth/me') return json(res, 200, { id: editor ? editorId : adminId, email: editor ? 'editor@example.test' : 'admin@example.test', display_name: editor ? 'Éditeur' : 'Admin', status: 'active', email_verified: true, permissions: editor ? ['advertising.read', 'advertising.write'] : ['advertising.read', 'advertising.manage', 'analytics.read'], mfa_enabled: true, mfa_required: false })
  if (url.pathname === '/api/v1/media') return json(res, 200, [])
  if (url.pathname === '/api/v1/publications' && req.method === 'GET') return json(res, 200, [{ id: articleId, language: 'fr', slug: 'article-test', title: 'Article publié', excerpt: 'Un résumé.', published_at: now }])
  if (url.pathname === '/api/v1/publications/fr/article-test') return json(res, 200, { id: articleId, language: 'fr', slug: 'article-test', title: 'Article publié', excerpt: 'Un résumé.', body: 'Le contenu de cet article.', published_at: now, media: [] })
  if (url.pathname.startsWith('/api/v1/community/publications/')) return json(res, 200, [])
  if (url.pathname === '/api/v1/advertising/campaigns' && req.method === 'GET' && (editor || admin)) return json(res, 200, campaign ? [campaign] : [])
  if (url.pathname === '/api/v1/advertising/campaigns' && req.method === 'POST' && editor) {
    if (body.destination_url === 'https://example.org/reject') return json(res, 422, { detail: [{ loc: ['body', 'destination_url'], msg: 'Invalid URL', type: 'value_error' }] })
    assert.equal(body.advertiser_name, 'Annonceur test'); assert.equal(body.headline, 'Campagne test'); assert.equal(body.destination_url, 'https://example.org/'); assert.equal(body.language, 'fr'); assert.equal(body.placement, 'homepage'); assert.equal(body.priority, 10); assert.equal(body.starts_at, '2027-03-01T10:00:00-05:00'); assert.equal(body.ends_at, '2027-03-31T10:00:00-04:00')
    writes++
    campaign = { ...body, id: campaignId, created_by: editorId, status: 'draft', version: 1, activated_by: null, activated_at: null, created_at: now, updated_at: now }
    events.push({ id: campaignId, actor_id: editorId, version: 1, action: 'advertisement.created', details: {}, occurred_at: now })
    return json(res, 201, campaign)
  }
  if (url.pathname === `/api/v1/advertising/campaigns/${campaignId}` && req.method === 'GET' && (editor || admin)) return json(res, 200, campaign)
  if (url.pathname === `/api/v1/advertising/campaigns/${campaignId}` && req.method === 'PUT' && editor) {
    assert.equal(body.expected_version, 1); assert.equal(body.description, 'Description corrigée')
    writes++; campaign = { ...campaign, ...body, status: 'draft', version: 2 }
    events.push({ id: editorId, actor_id: editorId, version: 2, action: 'advertisement.updated', details: {}, occurred_at: now })
    return json(res, 200, campaign)
  }
  if (url.pathname === `/api/v1/advertising/campaigns/${campaignId}/events` && (editor || admin)) return json(res, 200, events)
  if (url.pathname === `/api/v1/advertising/campaigns/${campaignId}/activate` && req.method === 'POST' && admin) {
    assert.equal(body.expected_version, 2); assert.equal(body.reason, 'Calendrier vérifié')
    writes++; campaign = { ...campaign, status: 'active', version: 3, activated_by: adminId, activated_at: now }
    events.push({ id: adminId, actor_id: adminId, version: 3, action: 'advertisement.activated', details: { reason: body.reason }, occurred_at: now })
    return json(res, 200, campaign)
  }
  if (url.pathname === `/api/v1/advertising/campaigns/${campaignId}/pause` && req.method === 'POST' && admin) {
    assert.equal(body.expected_version, 3); assert.equal(body.reason, 'Pause de test')
    writes++; campaign = { ...campaign, status: 'paused', version: 4 }
    events.push({ id: '00000000-0000-4000-8000-000000000025', actor_id: adminId, version: 4, action: 'advertisement.paused', details: { reason: body.reason }, occurred_at: now })
    return json(res, 200, campaign)
  }
  if (url.pathname === `/api/v1/advertising/campaigns/${campaignId}/archive` && req.method === 'POST' && admin) {
    assert.equal(body.expected_version, 4); assert.equal(body.reason, 'Fin de campagne')
    writes++; campaign = { ...campaign, status: 'archived', version: 5 }
    events.push({ id: '00000000-0000-4000-8000-000000000026', actor_id: adminId, version: 5, action: 'advertisement.archived', details: { reason: body.reason }, occurred_at: now })
    return json(res, 200, campaign)
  }
  if (url.pathname.startsWith('/api/v1/advertising/placements/')) return json(res, 200, campaign?.status === 'active' && url.pathname.endsWith('/homepage') ? [{ id: campaignId, version: campaign.version, advertiser_name: campaign.advertiser_name, label: 'Publicité', headline: campaign.headline, description: campaign.description, destination_url: campaign.destination_url, language: 'fr', placement: 'homepage', image: null }] : [])
  if (url.pathname === `/api/v1/analytics/advertisements/${campaignId}/receipt` && req.method === 'POST') { assert.equal(body.expected_version, 3); return json(res, 201, { token: 'ad-receipt', expires_at: '2099-01-01T00:00:00Z' }) }
  if (url.pathname === `/api/v1/analytics/publications/${articleId}/receipt` && req.method === 'POST') return json(res, 201, { token: 'article-receipt', expires_at: '2099-01-01T00:00:00Z' })
  if (url.pathname === '/api/v1/analytics/pages/receipt' && req.method === 'POST') {
    assert.equal(body.language, 'fr')
    assert(['home', 'articles', 'institutional'].includes(body.page_type))
    return json(res, 201, { token: `page-${body.page_type}`, expires_at: '2099-01-01T00:00:00Z' })
  }
  if (url.pathname === '/api/v1/analytics/events' && req.method === 'POST') { measurements.push(body); return json(res, 200, { recorded: true }) }
  if (url.pathname === '/api/v1/analytics/overview' && admin) return json(res, 200, { users: { active: 2 }, reports: {}, publications: { published: 1 }, live_languages: { fr: 1 }, comments: {}, community_reports: {}, subscribers: {}, newsletter_deliveries: {}, advertisements: { active: 1 } })
  if (url.pathname === '/api/v1/analytics/advertisements' && admin) return json(res, 200, [{ day: '2026-11-21', advertisement_id: campaignId, language: 'fr', source_version: 3, impressions: measurements.filter(item => item.event === 'ad.impression').length, clicks: measurements.filter(item => item.event === 'ad.click').length }])
  if (url.pathname === '/api/v1/analytics/publications' && admin) return json(res, 200, [{ day: '2026-11-21', publication_id: articleId, language: 'fr', source_version: 1, views: measurements.filter(item => item.event === 'article.view').length }])
  if (url.pathname === '/api/v1/analytics/audience/site' && admin) return json(res, 200, { start: '2026-11-01', end: '2026-11-30', page_measurement_started: '2026-11-21', page_coverage_complete: false, total_views: measurements.filter(item => ['article.view', 'page.view'].includes(item.event)).length, article_views: measurements.filter(item => item.event === 'article.view').length, other_page_views: measurements.filter(item => item.event === 'page.view').length, previous_total_views: null, daily: [{ day: '2026-11-21', views: measurements.filter(item => ['article.view', 'page.view'].includes(item.event)).length }], by_language: [{ name: 'fr', views: 2 }], by_page_type: [{ name: 'article', views: 1 }, { name: 'home', views: 1 }], top_articles: [{ publication_id: articleId, title: 'Article publié', views: 1 }] })
  if (url.pathname === `/api/v1/analytics/audience/publications/${articleId}` && admin) return json(res, 200, { publication_id: articleId, title: 'Article publié', start: '2026-11-01', end: '2026-11-30', total_views: 1, daily: [{ day: '2026-11-21', views: 1 }], by_language: [{ name: 'fr', views: 1 }], by_version: [{ name: '1', views: 1 }], active_likes: 0, public_comments: 0 })
  if (url.pathname === '/api/v1/analytics/audience/search' && admin) return json(res, 200, [{ publication_id: articleId, title: 'Article publié' }])
  return json(res, 404, { detail: 'Not found' })
})

async function freePort() {
  const server = createServer()
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve))
  const address = server.address(); assert(address && typeof address !== 'string')
  await new Promise(resolve => server.close(resolve))
  return address.port
}
async function until(check) { for (let i = 0; i < 50; i++) { if (check()) return; await delay(200) } assert(check(), 'Timed out waiting for measurement') }

let next
let browser
try {
  await new Promise(resolve => mock.listen(0, '127.0.0.1', resolve))
  const address = mock.address(); assert(address && typeof address !== 'string')
  const sitePort = await freePort()
  const base = `http://localhost:${sitePort}`
  next = spawn(process.execPath, [join(root, 'node_modules', 'next', 'dist', 'bin', 'next'), 'start', '-p', String(sitePort), '-H', 'localhost'], { cwd: root, env: { ...process.env, SOUPLAS_API_URL: `http://127.0.0.1:${address.port}`, SOUPLAS_PUBLIC_API_URL: `http://127.0.0.1:${address.port}`, WEB_SESSION_KEY: randomBytes(32).toString('base64') }, stdio: 'ignore', windowsHide: true })
  for (let i = 0; i < 80; i++) { try { if ((await fetch(base + '/compte/connexion')).ok) break } catch { /* wait */ } await delay(300) }
  const edge = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe'
  browser = await chromium.launch({ headless: true, executablePath: existsSync(edge) ? edge : undefined })
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } })
  const errors = []
  page.on('pageerror', error => errors.push(error.message))
  page.on('console', message => { if (['error', 'warning'].includes(message.type())) errors.push(message.text()) })
  await page.goto(base + '/compte/connexion')
  await page.getByLabel('Adresse email').fill('editor@example.test')
  await page.getByLabel('Mot de passe').fill('TestPassword123!')
  await page.getByRole('button', { name: /Se connecter/ }).click()
  await page.waitForURL('**/redaction')
  await page.getByRole('link', { name: 'Publicité', exact: true }).click()
  await page.getByRole('heading', { name: 'Publicité' }).waitFor()
  assert(await page.getByLabel('Texte alternatif de l’image').isDisabled())
  await page.getByLabel('Annonceur').fill('Annonceur test')
  await page.getByLabel('Titre de l’annonce').fill('Campagne test')
  await page.getByLabel('Description').fill('Un message publicitaire.')
  await page.getByLabel('Destination HTTPS').fill('https://example.org/')
  await page.getByLabel('Priorité').fill('10')
  await page.locator('input[name="starts_at"]').fill('2027-03-01T10:00')
  await page.locator('input[name="ends_at"]').fill('2027-03-31T10:00')
  await page.getByLabel('Destination HTTPS').fill('https://example.org/?campaign=1')
  await page.getByRole('button', { name: 'Créer le brouillon' }).click()
  await page.getByRole('alert').getByText('sans identifiants, paramètres').waitFor()
  assert.equal(writes, 0)
  await page.getByLabel('Annonceur').fill('Annonceur test')
  await page.getByLabel('Titre de l’annonce').fill('Campagne test')
  await page.getByLabel('Description').fill('Un message publicitaire.')
  await page.getByLabel('Destination HTTPS').fill('https://example.org/reject')
  await page.getByLabel('Priorité').fill('10')
  await page.locator('input[name="starts_at"]').fill('2027-03-01T10:00')
  await page.locator('input[name="ends_at"]').fill('2027-03-31T10:00')
  await page.getByRole('button', { name: 'Créer le brouillon' }).click()
  await page.getByRole('alert').getByText('L’API a refusé : Destination HTTPS').waitFor()
  assert.equal(writes, 0)
  await page.getByLabel('Annonceur').fill('Annonceur test')
  await page.getByLabel('Titre de l’annonce').fill('Campagne test')
  await page.getByLabel('Description').fill('Un message publicitaire.')
  await page.getByLabel('Destination HTTPS').fill('https://example.org/')
  await page.getByLabel('Priorité').fill('10')
  await page.locator('input[name="starts_at"]').fill('2027-03-01T10:00')
  await page.locator('input[name="ends_at"]').fill('2027-03-31T10:00')
  await page.getByRole('button', { name: 'Créer le brouillon' }).click()
  await page.waitForURL(`**/redaction/publicite/${campaignId}?succes=1`)
  assert.equal(writes, 1)
  assert.equal(await page.getByRole('button', { name: 'Activer l’annonce' }).count(), 0)
  await page.screenshot({ path: join(tmpdir(), 'souplas-advertising-draft.png'), fullPage: false })
  await page.getByLabel('Description').fill('Description corrigée')
  await page.getByRole('button', { name: 'Enregistrer la nouvelle version' }).click()
  await page.getByText('Description corrigée').first().waitFor()
  assert.equal(campaign.version, 2)
  await page.goto(base + '/redaction/administration/statistiques')
  await page.waitForURL('**/redaction')
  await page.goto(base + '/compte/connexion')
  await page.getByLabel('Adresse email').fill('admin@example.test')
  await page.getByLabel('Mot de passe').fill('TestPassword123!')
  await page.getByRole('button', { name: /Se connecter/ }).click()
  await page.waitForURL('**/redaction')
  await page.goto(base + `/redaction/publicite/${campaignId}`)
  await page.getByLabel('Motif de l’activation').fill('Calendrier vérifié')
  await page.getByRole('button', { name: 'Activer l’annonce' }).click()
  await page.getByText('Annonce activée').waitFor()
  assert.equal(campaign.status, 'active')
  await page.goto(base + '/fr?preview=0')
  await until(() => measurements.some(item => item.event === 'page.view' && item.token === 'page-home'))
  const ad = page.getByRole('article', { name: 'Publicité : Campagne test' })
  await ad.waitFor()
  await ad.scrollIntoViewIfNeeded()
  await until(() => measurements.some(item => item.event === 'ad.impression'))
  await page.screenshot({ path: join(tmpdir(), 'souplas-public-advertisement.png'), fullPage: false })
  await page.setViewportSize({ width: 390, height: 844 })
  await ad.scrollIntoViewIfNeeded()
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), 'Public advertisement overflows mobile viewport')
  assert.equal(measurements.filter(item => item.event === 'page.view' && item.token === 'page-home').length, 1)
  await page.screenshot({ path: join(tmpdir(), 'souplas-public-advertisement-mobile.png'), fullPage: false })
  await page.setViewportSize({ width: 1280, height: 900 })
  page.on('popup', popup => { void popup.close() })
  await ad.getByRole('link', { name: /Voir l’annonce/ }).click()
  await until(() => measurements.some(item => item.event === 'ad.click'))
  await page.goto(base + '/fr/informations/contact')
  await page.getByRole('heading', { name: 'Contact' }).waitFor()
  await until(() => measurements.some(item => item.event === 'page.view' && item.token === 'page-institutional'))
  await page.goto(base + '/fr/articles/article-test')
  await page.getByRole('heading', { name: 'Article publié' }).waitFor()
  await until(() => measurements.some(item => item.event === 'article.view'))
  assert.equal(measurements.filter(item => item.event === 'ad.impression').length, 1)
  assert.equal(measurements.filter(item => item.event === 'ad.click').length, 1)
  await page.goto(base + `/redaction/publicite/${campaignId}`)
  await page.getByLabel('Motif de la suspension').fill('Pause de test')
  await page.getByRole('button', { name: 'Suspendre l’annonce' }).click()
  await page.getByText('Annonce suspendue').waitFor()
  await page.goto(base + '/fr?preview=0')
  assert.equal(await page.getByRole('article', { name: 'Publicité : Campagne test' }).count(), 0)
  await page.goto(base + `/redaction/publicite/${campaignId}`)
  await page.getByLabel('Motif de l’archivage').fill('Fin de campagne')
  await page.getByRole('checkbox', { name: 'Je confirme l’archivage définitif.' }).check()
  await page.getByRole('button', { name: 'Archiver l’annonce' }).click()
  await page.getByText('Annonce archivée').waitFor()
  await page.goto(base + '/redaction/administration/statistiques')
  await page.getByRole('heading', { name: 'Statistiques' }).waitFor()
  await page.getByRole('heading', { name: 'Audience du site' }).waitFor()
  await page.getByText('Articles les plus lus').waitFor()
  await page.goto(base + `/redaction/administration/statistiques?kind=publications&identifier=${articleId}`)
  await page.getByRole('heading', { name: 'Audience : Article publié' }).waitFor()
  await page.getByLabel('Mesure').selectOption('advertisements')
  await page.getByRole('button', { name: 'Filtrer' }).click()
  await page.getByRole('columnheader', { name: 'Impressions' }).waitFor()
  assert.equal(await page.locator('tbody tr').first().locator('td').nth(4).textContent(), '1')
  assert.equal(await page.locator('tbody tr').first().locator('td').nth(5).textContent(), '1')
  await page.screenshot({ path: join(tmpdir(), 'souplas-operations-desktop.png'), fullPage: false })
  await page.setViewportSize({ width: 390, height: 844 })
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), 'Statistics page overflows mobile viewport')
  await page.screenshot({ path: join(tmpdir(), 'souplas-operations-mobile.png'), fullPage: false })
  await page.goto(base + '/redaction/administration/statistiques?start=2026-02-30&end=2026-03-01')
  await page.getByRole('alert').getByText('Indiquez deux dates valides').waitFor()
  assert.deepEqual(errors, [])
  assert.equal(writes, 5)
  console.log('Operations test passed: ad creation/update, independent activation, public impression/click, article view, pause/archive, statistics filters, mobile layout, no page errors.')
} finally {
  await browser?.close()
  next?.kill()
  mock.closeAllConnections()
  await new Promise(resolve => mock.close(resolve))
}
