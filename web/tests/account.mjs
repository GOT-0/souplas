import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { randomBytes } from 'node:crypto'
import { existsSync } from 'node:fs'
import { createServer } from 'node:http'
import { join } from 'node:path'
import { tmpdir } from 'node:os'
import { setTimeout as delay } from 'node:timers/promises'
import { chromium } from 'playwright'

const root = process.cwd()
const userId = '00000000-0000-4000-8000-000000000012'
const password = 'TestPassword123!'
let name = 'Lecteur Test'
let language = 'fr'
let notifications = true
let newsletter = null
let avatar = false
let loggedOut = false
let currentToken = 'access-1'
let refreshToken = 'refresh-1'
let expiredToken = null
let refreshCount = 0

function json(res, status, body) {
  res.writeHead(status, { 'content-type': 'application/json' })
  res.end(JSON.stringify(body))
}

const api = createServer(async (req, res) => {
  const url = new URL(req.url ?? '/', 'http://localhost')
  const path = url.pathname
  const chunks = []
  for await (const chunk of req) chunks.push(chunk)
  const raw = Buffer.concat(chunks)
  const body = req.headers['content-type']?.includes('application/json') && raw.length ? JSON.parse(raw.toString()) : {}
  if (path === '/api/v1/auth/login') {
    if (body.email !== 'reader@example.test' || body.password !== password) return json(res, 401, { detail: 'Bad credentials' })
    loggedOut = false
    currentToken = `access-${Math.random()}`
    refreshToken = `refresh-${Math.random()}`
    return json(res, 200, { access_token: currentToken, refresh_token: refreshToken, expires_in: 900, mfa_required: false })
  }
  if (path === '/api/v1/auth/refresh') {
    if (loggedOut || body.refresh_token !== refreshToken) return json(res, 401, { detail: 'Invalid session' })
    refreshCount += 1
    currentToken = `access-${Math.random()}`
    refreshToken = `refresh-${Math.random()}`
    return json(res, 200, { access_token: currentToken, refresh_token: refreshToken, expires_in: 900 })
  }
  if (path.startsWith('/api/v1/auth/avatar/') && req.method === 'GET') {
    res.writeHead(avatar ? 200 : 404, { 'content-type': 'image/webp' })
    return res.end(avatar ? Buffer.from('UklGRgIAAABXRUJQ') : undefined)
  }
  if (path.startsWith('/api/v1/publications') || path.startsWith('/api/v1/advertising')) return json(res, 200, [])
  if (path === '/api/v1/auth/me' && req.headers.authorization === `Bearer ${expiredToken}`) return json(res, 401, { detail: 'Expired access token' })
  if (req.headers.authorization !== `Bearer ${currentToken}` || loggedOut) return json(res, 401, { detail: 'Invalid session' })
  if (path === '/api/v1/auth/me' && req.method === 'GET') return json(res, 200, {
    id: userId, email: 'reader@example.test', display_name: name, status: 'active', email_verified: true,
    created_at: '2025-01-02T00:00:00Z', preferred_language: language,
    notification_email_enabled: notifications, avatar_url: avatar ? `/api/v1/auth/avatar/${userId}` : null,
    deletion_requested_at: null, permissions: ['profile.read_own', 'profile.update_own', 'comments.read_own'],
  })
  if (path === '/api/v1/community/comments/me' && req.method === 'GET') return json(res, 200, [])
  if (path === '/api/v1/auth/me' && req.method === 'PATCH') { name = body.display_name; res.writeHead(204); return res.end() }
  if (path === '/api/v1/auth/preferences' && req.method === 'PATCH') {
    language = body.preferred_language; notifications = body.notification_email_enabled
    res.writeHead(204); return res.end()
  }
  if (path === '/api/v1/auth/avatar' && req.method === 'POST') {
    avatar = true; return json(res, 201, { avatar_url: `/api/v1/auth/avatar/${userId}` })
  }
  if (path === '/api/v1/auth/change-password' && req.method === 'POST') {
    if (body.current_password !== password) return json(res, 400, { detail: 'Mot de passe actuel incorrect.' })
    res.writeHead(204); return res.end()
  }
  if (path === '/api/v1/auth/change-email' && req.method === 'POST') {
    if (body.current_password !== password) return json(res, 400, { detail: 'Mot de passe actuel incorrect.' })
    return json(res, 202, { email_configured: true })
  }
  if (path === '/api/v1/newsletter/account' && req.method === 'GET') return json(res, 200, { status: newsletter, language })
  if (path === '/api/v1/newsletter/account' && req.method === 'POST') { newsletter = 'pending'; return json(res, 202, { status: newsletter, language }) }
  if (path === '/api/v1/newsletter/account' && req.method === 'DELETE') { newsletter = 'unsubscribed'; res.writeHead(204); return res.end() }
  if (path === '/api/v1/auth/logout' && req.method === 'POST') { loggedOut = true; res.writeHead(204); return res.end() }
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
  await new Promise(resolve => api.listen(0, '127.0.0.1', resolve))
  const address = api.address(); assert(address && typeof address !== 'string')
  const sitePort = await freePort()
  const base = `http://localhost:${sitePort}`
  next = spawn(process.execPath, [join(root, 'node_modules', 'next', 'dist', 'bin', 'next'), 'start', '-p', String(sitePort), '-H', 'localhost'], {
    cwd: root, env: { ...process.env, SOUPLAS_API_URL: `http://127.0.0.1:${address.port}`, SOUPLAS_PUBLIC_BASE_URL: base, WEB_SESSION_KEY: randomBytes(32).toString('base64'), SOUPLAS_TRUST_PROXY_HEADERS: '1' }, stdio: 'ignore', windowsHide: true,
  })
  for (let i = 0; i < 80; i++) { try { if ((await fetch(base + '/compte/connexion')).ok) break } catch { /* wait */ } await delay(300) }
  const edge = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe'
  browser = await chromium.launch({ headless: true, executablePath: existsSync(edge) ? edge : undefined })
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } })
  await page.goto(base + '/compte/profil?lang=en')
  await page.waitForURL(/\/compte\/connexion/)
  await page.getByLabel('Adresse email').fill('reader@example.test')
  await page.getByLabel('Mot de passe').fill(password)
  await page.getByRole('button', { name: /Se connecter/ }).click()
  await page.waitForURL('**/compte/commentaires')
  await page.goto(base + '/compte/profil?lang=en')
  await page.getByRole('heading', { name: 'My profile' }).waitFor()
  await page.screenshot({ path: join(tmpdir(), 'souplas-account-profile-desktop.png'), fullPage: true })
  assert.match(await page.locator('.account-overview__facts').innerText(), /2025/)
  await page.getByRole('textbox', { name: 'Full name' }).fill('Nouveau Nom')
  await page.getByRole('button', { name: 'Save name' }).click()
  await page.waitForURL(/notice=profile/)
  await page.getByRole('heading', { name: 'Nouveau Nom' }).waitFor()
  await page.reload()
  await page.getByRole('heading', { name: 'Nouveau Nom' }).waitFor()
  await page.locator('input[name="avatar"]').setInputFiles({ name: 'portrait.png', mimeType: 'image/png', buffer: Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/S1sAAAAASUVORK5CYII=', 'base64') })
  await page.getByRole('button', { name: 'Save photo' }).click()
  await page.waitForURL(/notice=avatar/)
  assert(avatar)
  assert.equal(await page.locator('.account-overview__avatar img').count(), 1)
  expiredToken = currentToken
  await page.goto(base + '/compte/profil?lang=en')
  await page.getByRole('heading', { name: 'My profile' }).waitFor()
  assert.equal(new URL(page.url()).pathname, '/compte/profil')
  assert.equal(new URL(page.url()).searchParams.get('lang'), 'en')
  assert.equal(refreshCount, 1)
  await page.getByRole('link', { name: /Account settings/ }).click()
  await page.getByRole('heading', { name: 'Account settings' }).waitFor()
  await page.screenshot({ path: join(tmpdir(), 'souplas-account-settings-desktop.png'), fullPage: true })
  await page.getByRole('combobox', { name: 'Preferred language' }).selectOption('ht')
  await page.getByLabel('Receive optional email notifications').uncheck()
  await page.getByRole('button', { name: 'Save preferences' }).click()
  await page.waitForURL(/lang=ht.*notice=preferences/)
  assert.equal(language, 'ht'); assert.equal(notifications, false)
  await page.getByRole('heading', { name: 'Paramèt kont' }).waitFor()
  await page.goto(base + '/compte/parametres?lang=en')
  await page.getByRole('button', { name: 'Request subscription' }).click()
  await page.waitForURL(/notice=newsletter/)
  assert.equal(newsletter, 'pending')
  const security = page.locator('#settings-security').locator('..')
  await security.getByLabel('Current password').fill('wrong')
  await security.getByLabel('New password', { exact: true }).fill('AnotherPassword123!')
  await security.getByLabel('Confirm new password').fill('AnotherPassword123!')
  await security.getByRole('button', { name: 'Change password' }).click()
  await page.getByRole('alert').getByText('Current password is incorrect.').waitFor()
  await security.getByLabel('Current password').fill(password)
  await security.getByLabel('New password', { exact: true }).fill('AnotherPassword123!')
  await security.getByLabel('Confirm new password').fill('AnotherPassword123!')
  await security.getByRole('button', { name: 'Change password' }).click()
  await page.waitForURL(/notice=password/)
  await page.getByRole('textbox', { name: 'New email address' }).fill('new@example.test')
  await page.getByLabel('Current password').first().fill('wrong')
  await page.getByRole('button', { name: 'Send verification link' }).click()
  await page.getByRole('alert').getByText('Current password is incorrect.').waitFor()
  await page.goto(base + '/fr')
  const menu = page.getByLabel('Account menu')
  await page.goto(base + '/en')
  await menu.click()
  assert(await page.locator('.site-nav__profile').evaluate(node => node.open))
  assert.equal(await page.getByRole('link', { name: 'Editorial workspace' }).count(), 0)
  await page.keyboard.press('Escape')
  assert(!(await page.locator('.site-nav__profile').evaluate(node => node.open)))
  await menu.click(); await page.locator('main').click({ position: { x: 20, y: 20 } })
  assert(!(await page.locator('.site-nav__profile').evaluate(node => node.open)))
  await menu.click()
  await page.getByRole('link', { name: 'My profile' }).click()
  await page.waitForURL(/\/compte\/profil\?lang=en/)
  await page.setViewportSize({ width: 390, height: 844 })
  assert((await page.evaluate(() => document.documentElement.scrollWidth)) <= 390)
  await page.screenshot({ path: join(tmpdir(), 'souplas-account-profile-mobile.png'), fullPage: true })
  await page.goto(base + '/compte/parametres?lang=en')
  assert((await page.evaluate(() => document.documentElement.scrollWidth)) <= 390)
  await page.screenshot({ path: join(tmpdir(), 'souplas-account-settings-mobile.png'), fullPage: true })
  await page.goto(base + '/ht')
  await page.getByRole('button', { name: 'Louvri meni prensipal' }).click()
  await page.getByLabel('Meni kont').click()
  await page.getByRole('button', { name: 'Dekonekte' }).click()
  await page.getByRole('link', { name: 'Konekte' }).waitFor()
  assert(loggedOut)
  assert(!(await page.context().cookies()).some(cookie => cookie.name === 'souplas_session'))
  assert.equal(new URL(page.url()).pathname, '/ht')
  await page.goto(base + '/compte/parametres?lang=ht')
  await page.waitForURL(/\/compte\/connexion/)
  await page.getByLabel('Adresse email').fill('reader@example.test')
  await page.getByLabel('Mot de passe').fill(password)
  await page.getByRole('button', { name: /Se connecter/ }).click()
  await page.waitForURL('**/compte/commentaires')
  await page.goto(base + '/compte/profil?lang=ht')
  await page.getByRole('heading', { name: 'Pwofil mwen' }).waitFor()
  console.log('Account smoke passed: profile, avatar, token refresh, preferences, newsletter, password, validation, menu, logout, private route protection, reconnect, desktop/mobile and FR/HT/EN.')
} finally {
  await browser?.close()
  next?.kill()
  await new Promise(resolve => api.close(resolve))
}
