import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { randomBytes } from 'node:crypto'
import { existsSync, mkdirSync } from 'node:fs'
import { createServer } from 'node:http'
import { join } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'
import { chromium } from 'playwright'

const root = process.cwd()
const publicationId = '00000000-0000-4000-8000-000000000031'
const actorId = '00000000-0000-4000-8000-000000000032'
const date = '2026-11-20T12:00:00Z'
const translation = (title, body) => ({ language: 'fr', slug: 'article-test', title, excerpt: 'Résumé test', body })
const snapshot = (version, title, body) => ({ id: publicationId, title, source_report_id: actorId, status: 'draft', version, languages: ['fr'], geographic_scope: 'regional', category: 'economie', country_code: 'HT', department_code: 'HT-OU', geography_needs_review: false, translations: [translation(title, body)], media: [] })
const revisions = [1, 2].map(version => ({ version, actor_id: actorId, created_at: date, snapshot: snapshot(version, version === 1 ? 'Premier titre' : 'Titre corrigé', version === 1 ? 'Premier texte' : 'Texte corrigé') }))
let publication = snapshot(2, 'Titre corrigé', 'Texte corrigé')
let restoreCount = 0
let auditCalls = []
const headers = { 'content-type': 'application/json', 'access-control-allow-origin': '*', 'access-control-allow-methods': 'GET,POST,OPTIONS', 'access-control-allow-headers': 'content-type,authorization' }
const json = (res, status, body) => { res.writeHead(status, headers); res.end(JSON.stringify(body)) }
const mock = createServer(async (req, res) => {
  if (req.method === 'OPTIONS') { res.writeHead(204, headers); return res.end() }
  const url = new URL(req.url ?? '/', 'http://localhost')
  const chunks = []
  for await (const chunk of req) chunks.push(chunk)
  const body = chunks.length ? JSON.parse(Buffer.concat(chunks).toString()) : {}
  const editor = req.headers.authorization === 'Bearer editor-access'
  const admin = req.headers.authorization === 'Bearer admin-access'
  if (url.pathname === '/api/v1/auth/login') return json(res, 200, { access_token: body.email === 'admin@example.test' ? 'admin-access' : 'editor-access', refresh_token: 'refresh', expires_in: 900, mfa_required: false })
  if (url.pathname === '/api/v1/auth/me') return json(res, 200, { id: actorId, email: editor ? 'editor@example.test' : 'admin@example.test', display_name: editor ? 'Éditeur' : 'Admin', status: 'active', email_verified: true, permissions: editor ? ['publications.read', 'publications.write', 'publications.restore'] : ['publications.read', 'audit.read'], mfa_enabled: true, mfa_required: false })
  if (url.pathname === '/api/v1/publications/geography/countries') return json(res, 200, [{ code: 'HT', alpha3: 'HTI', name: 'Haiti', continent: 'America' }])
  if (url.pathname === '/api/v1/publications/geography/departments') return json(res, 200, [{ code: 'HT-OU', name: 'Ouest' }])
  const base = `/api/v1/editorial/publications/${publicationId}`
  if (url.pathname === base && req.method === 'GET' && (editor || admin)) return json(res, 200, publication)
  if (url.pathname === `${base}/revisions` && (editor || admin)) {
    const offset = Number(url.searchParams.get('offset') || 0)
    return json(res, 200, revisions.slice(offset, offset + 10))
  }
  if (url.pathname === `${base}/revisions/1` && (editor || admin)) return json(res, 200, revisions[0])
  if (url.pathname === `${base}/events` && (editor || admin)) return json(res, 200, [{ version: 1, actor_id: actorId, action: 'publication.created', details: {}, occurred_at: date }])
  if (url.pathname === `${base}/restore` && req.method === 'POST' && editor) {
    assert.deepEqual(body, { expected_version: 2, revision_version: 1, reason: 'Retour au texte initial' })
    restoreCount++
    publication = snapshot(3, 'Premier titre', 'Premier texte')
    revisions.push({ version: 3, actor_id: actorId, created_at: date, snapshot: publication })
    return json(res, 200, publication)
  }
  if (url.pathname === '/api/v1/audit/events' && admin) {
    auditCalls.push(new URLSearchParams(url.searchParams))
    const offset = Number(url.searchParams.get('offset') || 0)
    return json(res, 200, Array.from({ length: offset ? 1 : 20 }, (_, index) => ({ event_id: `00000000-0000-4000-8000-${String(index + offset + 100).padStart(12, '0')}`, domain: 'editorial', entity_type: 'publication', entity_id: publicationId, actor_id: actorId, action: 'publication.updated', version: index + 1, occurred_at: date })))
  }
  return json(res, 404, { detail: 'Not found' })
})
async function freePort() {
  const server = createServer()
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve))
  const address = server.address(); assert(address && typeof address !== 'string')
  await new Promise(resolve => server.close(resolve))
  return address.port
}

let next
let browser
try {
  await new Promise(resolve => mock.listen(0, '127.0.0.1', resolve))
  const address = mock.address(); assert(address && typeof address !== 'string')
  const sitePort = await freePort()
  const base = `http://localhost:${sitePort}`
  next = spawn(process.execPath, [join(root, 'node_modules', 'next', 'dist', 'bin', 'next'), 'start', '-p', String(sitePort), '-H', 'localhost'], { cwd: root, env: { ...process.env, SOUPLAS_API_URL: `http://127.0.0.1:${address.port}`, WEB_SESSION_KEY: randomBytes(32).toString('base64') }, stdio: 'ignore', windowsHide: true })
  for (let i = 0; i < 80; i++) { try { if ((await fetch(base + '/compte/connexion')).ok) break } catch { /* wait */ } await delay(300) }
  const edge = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe'
  browser = await chromium.launch({ headless: true, executablePath: existsSync(edge) ? edge : undefined })
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } })
  const artifacts = join(root, 'tests', '.artifacts')
  mkdirSync(artifacts, { recursive: true })
  const errors = []
  page.on('pageerror', error => errors.push(error.message))
  await page.goto(base + '/compte/connexion')
  await page.getByLabel('Adresse email').fill('editor@example.test')
  await page.getByLabel('Mot de passe').fill('TestPassword123!')
  await page.getByRole('button', { name: /Se connecter/ }).click()
  await page.waitForURL('**/redaction')
  await page.goto(`${base}/redaction/publications/${publicationId}`)
  await page.getByRole('heading', { name: 'Révisions conservées' }).waitFor()
  assert.equal(await page.locator('select[name="department_code"]').inputValue(), 'HT-OU')
  await page.getByRole('link', { name: /Version 1/ }).click()
  await page.getByText('Modifiée').waitFor()
  await page.getByText('Premier texte').waitFor()
  await page.screenshot({ path: join(artifacts, 'editorial-revision-desktop.png'), fullPage: true })
  await page.getByLabel('Motif de la restauration').fill('Retour au texte initial')
  await page.getByRole('button', { name: 'Restaurer la révision 1' }).click()
  await page.waitForURL(`**/redaction/publications/${publicationId}?succes=1`)
  await page.getByText('Modifications enregistrées.').waitFor()
  assert.equal(restoreCount, 1)
  await page.goto(base + '/compte/connexion')
  await page.getByLabel('Adresse email').fill('admin@example.test')
  await page.getByLabel('Mot de passe').fill('TestPassword123!')
  await page.getByRole('button', { name: /Se connecter/ }).click()
  await page.waitForURL('**/redaction')
  await page.goto(`${base}/redaction/publications/${publicationId}/revisions/1`)
  assert.equal(await page.getByRole('button', { name: /Restaurer/ }).count(), 0)
  await page.goto(base + '/redaction/administration/audit')
  await page.getByRole('heading', { name: 'Journal d’audit' }).waitFor()
  await page.screenshot({ path: join(artifacts, 'audit-desktop.png'), fullPage: true })
  await page.getByLabel('Domaine').selectOption('editorial')
  await page.getByLabel('Du', { exact: true }).fill('2026-11-01')
  await page.getByLabel('Au', { exact: true }).fill('2026-11-21')
  await page.getByLabel('Identifiant de l’entité').fill(publicationId)
  await page.getByLabel('Identifiant de l’acteur').fill(actorId)
  await page.getByRole('button', { name: 'Filtrer' }).click()
  await page.waitForURL('**/redaction/administration/audit?*')
  await page.getByRole('link', { name: /Suivant/ }).click()
  await page.getByText('page 2').waitFor()
  const filtered = auditCalls.at(-1)
  assert.equal(filtered.get('domain'), 'editorial')
  assert.equal(filtered.get('entity_id'), publicationId)
  assert.equal(filtered.get('actor_id'), actorId)
  assert.equal(filtered.get('start'), '2026-11-01T00:00:00Z')
  assert.equal(filtered.get('end'), '2026-11-21T23:59:59.999Z')
  assert.equal(filtered.get('offset'), '20')
  const beforeInvalid = auditCalls.length
  await page.goto(base + '/redaction/administration/audit?start=2026-11-01&end=2026-12-15')
  await page.getByText('Indiquez deux dates valides sur 31 jours calendaires maximum.').waitFor()
  assert.equal(auditCalls.length, beforeInvalid)
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto(base + '/redaction/administration/audit')
  await page.screenshot({ path: join(artifacts, 'audit-mobile.png'), fullPage: true })
  const overflow = await page.evaluate(() => ({ width: document.documentElement.scrollWidth, elements: [...document.querySelectorAll('body *')].filter(element => element.getBoundingClientRect().right > 390).slice(0, 8).map(element => `${element.tagName}.${element.className}`) }))
  assert(overflow.width <= 390, JSON.stringify(overflow))
  assert.deepEqual(errors, [])
  console.log('Editorial history passed: revisions, comparison, restoration, RBAC, audit filters and pagination.')
} finally {
  await browser?.close()
  next?.kill()
  mock.closeAllConnections()
  await new Promise(resolve => mock.close(resolve))
}
