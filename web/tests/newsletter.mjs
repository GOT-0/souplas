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
const editorId = '00000000-0000-4000-8000-000000000011'
const adminId = '00000000-0000-4000-8000-000000000012'
const campaignId = '00000000-0000-4000-8000-000000000013'
const articleId = '00000000-0000-4000-8000-000000000014'
const articleId2 = '00000000-0000-4000-8000-000000000015'
const now = '2026-11-21T12:00:00Z'
let campaign = null
let writes = 0
const events = []
const json = (res, status, body) => { res.writeHead(status, { 'content-type': 'application/json' }); res.end(JSON.stringify(body)) }
const mock = createServer(async (req, res) => {
  const url = new URL(req.url ?? '/', 'http://localhost')
  const chunks = []
  for await (const chunk of req) chunks.push(chunk)
  const body = chunks.length ? JSON.parse(Buffer.concat(chunks).toString()) : {}
  const editor = req.headers.authorization === 'Bearer editor-access'
  const admin = req.headers.authorization === 'Bearer admin-access'
  if (url.pathname === '/api/v1/auth/login') return json(res, 200, { access_token: body.email === 'editor@example.test' ? 'editor-access' : 'admin-access', refresh_token: 'refresh', expires_in: 900, mfa_required: false })
  if (url.pathname === '/api/v1/auth/me') return json(res, 200, { id: editor ? editorId : adminId, email: editor ? 'editor@example.test' : 'admin@example.test', display_name: editor ? 'Éditeur' : 'Admin', status: 'active', email_verified: true, permissions: editor ? ['newsletter.read', 'newsletter.write'] : ['newsletter.read', 'newsletter.write', 'newsletter.send', 'newsletter.subscribers.read'], mfa_enabled: true, mfa_required: false })
  if (url.pathname === '/api/v1/publications' && req.method === 'GET') {
    if (url.searchParams.get('language') !== 'fr') return json(res, 200, [])
    if (url.searchParams.get('offset') === '0') return json(res, 200, [{ id: articleId, language: 'fr', slug: 'article-test', title: 'Un article publié', excerpt: 'Résumé.', published_at: now }, ...Array.from({ length: 19 }, (_, index) => ({ id: `00000000-0000-4000-8000-${String(index + 100).padStart(12, '0')}`, language: 'fr', slug: `autre-${index}`, title: `Autre article ${index + 1}`, excerpt: 'Résumé.', published_at: now }))])
    return json(res, 200, url.searchParams.get('offset') === '20' ? [{ id: articleId2, language: 'fr', slug: 'article-suivant', title: 'Article de la page suivante', excerpt: 'Second résumé.', published_at: now }] : [])
  }
  if (url.pathname === '/api/v1/newsletter/campaigns' && req.method === 'GET' && (editor || admin)) return json(res, 200, campaign ? [campaign] : [])
  if (url.pathname === '/api/v1/newsletter/campaigns' && req.method === 'POST' && editor) {
    assert.deepEqual(body.publication_ids, [articleId, articleId2]); assert.equal(body.language, 'fr'); assert.equal(body.subject, 'Édition de test')
    writes++
    campaign = { id: campaignId, language: 'fr', subject: body.subject, introduction: body.introduction, status: 'draft', version: 1, created_by: editorId, queued_by: null, queued_at: null, recipient_count: 0, created_at: now, updated_at: now, articles: [{ publication_id: articleId, source_revision: 3, position: 0, slug: 'article-test', title: 'Un article publié', excerpt: 'Résumé.' }, { publication_id: articleId2, source_revision: 2, position: 1, slug: 'article-suivant', title: 'Article de la page suivante', excerpt: 'Second résumé.' }], deliveries: {} }
    events.push({ version: 1, action: 'campaign.created', details: {}, occurred_at: now })
    return json(res, 201, campaign)
  }
  if (url.pathname === `/api/v1/newsletter/campaigns/${campaignId}` && req.method === 'GET' && (editor || admin)) return json(res, 200, campaign)
  if (url.pathname === `/api/v1/newsletter/campaigns/${campaignId}/events` && (editor || admin)) return json(res, 200, events)
  if (url.pathname === `/api/v1/newsletter/campaigns/${campaignId}` && req.method === 'PUT' && editor) {
    assert.equal(body.expected_version, 1); assert.deepEqual(body.publication_ids, [articleId, articleId2]); assert.equal(body.subject, 'Édition corrigée')
    campaign = { ...campaign, subject: body.subject, introduction: body.introduction, version: 2 }
    events.push({ version: 2, action: 'campaign.updated', details: {}, occurred_at: now }); writes++
    return json(res, 200, campaign)
  }
  if (url.pathname === `/api/v1/newsletter/campaigns/${campaignId}/queue` && admin) {
    assert.equal(body.expected_version, 2)
    campaign = { ...campaign, status: 'queued', version: 3, queued_by: adminId, queued_at: now, recipient_count: 4, deliveries: { pending: 4 } }
    events.push({ version: 3, action: 'campaign.queued', details: {}, occurred_at: now }); writes++
    return json(res, 200, campaign)
  }
  if (url.pathname === `/api/v1/newsletter/campaigns/${campaignId}/cancel` && admin) {
    assert.equal(body.expected_version, 3); assert.equal(body.reason, 'Erreur dans le calendrier')
    campaign = { ...campaign, status: 'cancelled', version: 4, deliveries: { discarded: 4 } }
    events.push({ version: 4, action: 'campaign.cancelled', details: { reason: body.reason }, occurred_at: now }); writes++
    return json(res, 200, campaign)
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
  next = spawn(process.execPath, [join(root, 'node_modules', 'next', 'dist', 'bin', 'next'), 'start', '-p', String(sitePort), '-H', 'localhost'], {
    cwd: root, env: { ...process.env, SOUPLAS_API_URL: `http://127.0.0.1:${address.port}`, WEB_SESSION_KEY: randomBytes(32).toString('base64') }, stdio: 'ignore', windowsHide: true,
  })
  for (let i = 0; i < 80; i++) { try { if ((await fetch(base + '/compte/connexion')).ok) break } catch { /* wait */ } await delay(300) }
  const edge = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe'
  browser = await chromium.launch({ headless: true, executablePath: existsSync(edge) ? edge : undefined })
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } })
  const errors = []
  page.on('pageerror', error => errors.push(error.message))
  await page.goto(base + '/compte/connexion')
  await page.getByLabel('Adresse email').fill('editor@example.test')
  await page.getByLabel('Mot de passe').fill('TestPassword123!')
  await page.getByRole('button', { name: /Se connecter/ }).click()
  await page.waitForURL('**/redaction')
  await page.getByRole('link', { name: 'Newsletter', exact: true }).click()
  await page.getByRole('heading', { name: 'Newsletter' }).waitFor()
  await page.getByRole('textbox', { name: 'Objet' }).fill('Édition de test')
  await page.getByRole('textbox', { name: 'Introduction' }).fill('Un message de test.')
  await page.getByRole('button', { name: 'Créer le brouillon' }).click()
  await page.getByRole('alert').getByText('Vérifiez les champs').waitFor()
  assert.equal(writes, 0)
  await page.getByRole('textbox', { name: 'Objet' }).fill('Édition de test')
  await page.getByRole('textbox', { name: 'Introduction' }).fill('Un message de test.')
  await page.getByRole('checkbox', { name: 'Un article publié' }).waitFor()
  await page.getByRole('checkbox', { name: 'Un article publié' }).check()
  await page.getByRole('button', { name: 'Suivant →' }).click()
  await page.getByRole('checkbox', { name: 'Article de la page suivante' }).check()
  await page.getByRole('button', { name: 'Créer le brouillon' }).click()
  await page.waitForURL(`**/redaction/newsletter/${campaignId}?succes=1`)
  await page.getByRole('heading', { name: 'Édition de test' }).waitFor()
  await page.screenshot({ path: join(tmpdir(), 'souplas-newsletter-draft.png'), fullPage: true })
  assert.equal(await page.getByRole('button', { name: 'Mettre en file' }).count(), 0)
  await page.getByRole('textbox', { name: 'Objet' }).fill('Édition corrigée')
  await page.getByRole('button', { name: 'Enregistrer la nouvelle version' }).click()
  await page.getByRole('heading', { name: 'Édition corrigée' }).waitFor()
  assert.equal(campaign.version, 2)
  await page.goto(base + '/compte/connexion')
  await page.getByLabel('Adresse email').fill('admin@example.test')
  await page.getByLabel('Mot de passe').fill('TestPassword123!')
  await page.getByRole('button', { name: /Se connecter/ }).click()
  await page.waitForURL('**/redaction')
  await page.goto(base + `/redaction/newsletter/${campaignId}`)
  await page.getByRole('heading', { name: 'Édition corrigée' }).waitFor()
  await page.getByRole('checkbox', { name: /J’ai relu le contenu/ }).check()
  await page.getByRole('button', { name: 'Mettre en file' }).click()
  await page.getByText('4 destinataire(s) au moment de la mise en file').waitFor()
  assert.equal(campaign.status, 'queued')
  await page.getByRole('textbox', { name: 'Motif de l’annulation' }).fill('Erreur dans le calendrier')
  await page.getByRole('button', { name: 'Annuler la campagne' }).click()
  await page.getByText('Campagne annulée').waitFor()
  assert.equal(campaign.status, 'cancelled')
  await page.screenshot({ path: join(tmpdir(), 'souplas-newsletter-desktop.png'), fullPage: false })
  await page.setViewportSize({ width: 390, height: 844 })
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), 'Newsletter page overflows mobile viewport')
  await page.screenshot({ path: join(tmpdir(), 'souplas-newsletter-mobile.png'), fullPage: false })
  assert.equal(writes, 4)
  assert.deepEqual(errors, [])
  console.log('Newsletter test passed: invalid draft, article selection across pages, creation, update, independent queue, cancellation, mobile width, no page errors.')
} finally {
  await browser?.close()
  next?.kill()
  mock.closeAllConnections()
  await new Promise(resolve => mock.close(resolve))
}
