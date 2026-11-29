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
const now = '2026-11-21T12:00:00Z'
const subscribers = Array.from({ length: 21 }, (_, index) => ({
  id: `00000000-0000-4000-8000-${String(index + 1).padStart(12, '0')}`,
  email: `abonne-${index + 1}@example.test`,
  language: index === 20 ? 'ht' : 'fr',
  status: index === 20 ? 'active' : 'pending',
  version: index === 20 ? 2 : 1,
  requested_at: now,
  confirmed_at: index === 20 ? now : null,
  unsubscribed_at: null,
}))
let listRequests = 0
let eventRequests = 0
const json = (res, status, body) => { res.writeHead(status, { 'content-type': 'application/json' }); res.end(JSON.stringify(body)) }
const mock = createServer(async (req, res) => {
  const url = new URL(req.url ?? '/', 'http://localhost')
  const chunks = []
  for await (const chunk of req) chunks.push(chunk)
  const body = chunks.length ? JSON.parse(Buffer.concat(chunks).toString()) : {}
  const admin = req.headers.authorization === 'Bearer admin-access'
  if (url.pathname === '/api/v1/auth/login') return json(res, 200, { access_token: body.email === 'admin@example.test' ? 'admin-access' : 'reader-access', refresh_token: 'refresh', expires_in: 900, mfa_required: false })
  if (url.pathname === '/api/v1/auth/me') return json(res, 200, { id: '00000000-0000-4000-8000-000000000099', email: admin ? 'admin@example.test' : 'reader@example.test', display_name: admin ? 'Admin' : 'Lecteur', status: 'active', email_verified: true, permissions: admin ? ['analytics.read', 'newsletter.subscribers.read'] : ['profile.read_own'], mfa_enabled: admin, mfa_required: false })
  if (url.pathname === '/api/v1/analytics/overview' && admin) return json(res, 200, { users: {}, reports: {}, publications: {}, comments: {}, community_reports: {} })
  if (url.pathname === '/api/v1/newsletter/subscribers' && admin) {
    listRequests++
    let items = subscribers
    if (url.searchParams.has('status')) items = items.filter(item => item.status === url.searchParams.get('status'))
    if (url.searchParams.has('language')) items = items.filter(item => item.language === url.searchParams.get('language'))
    return json(res, 200, items.slice(Number(url.searchParams.get('offset') ?? 0), Number(url.searchParams.get('offset') ?? 0) + Number(url.searchParams.get('limit') ?? 20)))
  }
  if (url.pathname === `/api/v1/newsletter/subscribers/${subscribers[20].id}/events` && admin) {
    eventRequests++
    return json(res, 200, [
      { version: 1, action: 'subscription.requested', details: { language: 'ht', status: 'pending', generation: 1 }, occurred_at: now },
      { version: 2, action: 'subscription.confirmed', details: { language: 'ht', status: 'active', generation: 1 }, occurred_at: now },
    ])
  }
  if (url.pathname.startsWith('/api/v1/newsletter/')) return json(res, 403, { detail: 'Accès refusé' })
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
  await page.getByLabel('Adresse email').fill('admin@example.test')
  await page.getByLabel('Mot de passe').fill('TestPassword123!')
  await page.getByRole('button', { name: /Se connecter/ }).click()
  await page.waitForURL('**/redaction')
  await page.getByRole('link', { name: 'Administration', exact: true }).click()
  await page.getByRole('link', { name: /Abonnements newsletter/ }).click()
  await page.getByRole('heading', { name: 'Abonnements' }).waitFor()
  await page.getByText('abonne-1@example.test').waitFor()
  assert.equal(await page.getByText('abonne-21@example.test').count(), 0)
  await page.getByRole('link', { name: 'Suivant →' }).click()
  await page.getByText('abonne-21@example.test').waitFor()
  await page.getByRole('combobox', { name: 'État' }).selectOption('active')
  await page.getByRole('combobox', { name: 'Langue' }).selectOption('ht')
  await page.getByRole('button', { name: 'Filtrer' }).click()
  await page.waitForURL(/status=active.*language=ht/)
  await page.getByText('abonne-21@example.test').waitFor()
  assert.equal(await page.getByText('abonne-1@example.test').count(), 0)
  await page.getByRole('link', { name: 'Historique de abonne-21@example.test' }).click()
  await page.getByRole('heading', { name: 'Historique de abonne-21@example.test' }).waitFor()
  await page.getByText('Abonnement confirmé').waitFor()
  assert(eventRequests > 0 && listRequests >= 3)
  await page.screenshot({ path: join(tmpdir(), 'souplas-subscriptions-desktop.png'), fullPage: false })
  await page.setViewportSize({ width: 390, height: 844 })
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), 'Subscriptions page overflows mobile viewport')
  await page.screenshot({ path: join(tmpdir(), 'souplas-subscriptions-mobile.png'), fullPage: false })
  const reader = await browser.newPage()
  await reader.goto(base + '/compte/connexion')
  await reader.getByLabel('Adresse email').fill('reader@example.test')
  await reader.getByLabel('Mot de passe').fill('TestPassword123!')
  await reader.getByRole('button', { name: /Se connecter/ }).click()
  await reader.waitForURL('**/compte/acces')
  const before = listRequests
  await reader.goto(base + '/redaction/administration/abonnements')
  await reader.waitForURL('**/compte/acces')
  assert.equal(listRequests, before)
  assert.deepEqual(errors, [])
  console.log('Subscription test passed: admin access, filters, pagination, consent history, mobile width, reader denial.')
} finally {
  await browser?.close()
  next?.kill()
  await new Promise(resolve => mock.close(resolve))
}
