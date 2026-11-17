import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { randomBytes } from 'node:crypto'
import { existsSync, mkdirSync } from 'node:fs'
import { createServer } from 'node:http'
import { join } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'
import { chromium } from 'playwright'

const root = process.cwd()
const userId = '00000000-0000-4000-8000-000000000012'
const adminId = '00000000-0000-4000-8000-000000000013'
const readerPassword = ' TestPassword123! '
let mfaEnabled = false
let assigned = false
let approved = false
let moderated = false
let refreshed = false
const json = (res, status, body) => { res.writeHead(status, { 'content-type': 'application/json' }); res.end(JSON.stringify(body)) }
const mock = createServer(async (req, res) => {
  const url = new URL(req.url ?? '/', 'http://localhost')
  const chunks = []
  for await (const chunk of req) chunks.push(chunk)
  const body = chunks.length ? JSON.parse(Buffer.concat(chunks).toString()) : {}
  const bearer = req.headers.authorization ?? ''
  if (url.pathname === '/api/v1/auth/register') { assert.equal(body.password, readerPassword); return json(res, 202, { message: 'ok' }) }
  if (url.pathname === '/api/v1/auth/login') {
    if (body.email === 'reader@example.test') assert.equal(body.password, readerPassword)
    const admin = body.email === 'admin@example.test'
    return json(res, 200, { access_token: admin ? 'admin-access' : 'reader-access', refresh_token: admin ? 'admin-refresh' : 'reader-refresh', expires_in: 900, mfa_required: admin && !mfaEnabled })
  }
  if (url.pathname === '/api/v1/auth/refresh' && body.refresh_token === 'reader-refresh') {
    refreshed = true
    return json(res, 200, { access_token: 'reader-access-2', refresh_token: 'reader-refresh-2', expires_in: 900, mfa_required: false })
  }
  if (url.pathname === '/api/v1/auth/me') {
    if (bearer === 'Bearer reader-access' || bearer === 'Bearer reader-access-2') return json(res, 200, { id: userId, email: 'reader@example.test', display_name: 'Lecteur', status: 'active', email_verified: true, permissions: ['profile.read_own'], mfa_enabled: false, mfa_required: false })
    if (bearer === 'Bearer admin-access') return json(res, 200, { id: adminId, email: 'admin@example.test', display_name: 'Admin', status: 'active', email_verified: true, permissions: mfaEnabled ? ['profile.read_own', 'users.read', 'users.activate', 'roles.assign', 'roles.revoke', 'analytics.read', 'comments.moderate', 'audit.read'] : [], mfa_enabled: mfaEnabled, mfa_required: !mfaEnabled })
    return json(res, 401, { detail: 'Identifiants ou session invalides.' })
  }
  if (url.pathname === '/api/v1/auth/mfa/setup' && bearer === 'Bearer admin-access') return json(res, 200, { provisioning_uri: 'otpauth://totp/SouPlas:test?secret=TESTONLY' })
  if (url.pathname === '/api/v1/auth/mfa/confirm' && bearer === 'Bearer admin-access') { mfaEnabled = true; return json(res, 200, { recovery_codes: ['test-recovery-one', 'test-recovery-two'] }) }
  if (url.pathname === '/api/v1/identity/users' && bearer === 'Bearer admin-access' && mfaEnabled) return json(res, 200, [{ id: userId, email: 'reader@example.test', display_name: 'Lecteur', status: approved ? 'active' : 'pending', email_verified: false, admin_approved: approved, roles: assigned ? ['reader', 'reporter'] : ['reader'] }])
  if (url.pathname === `/api/v1/identity/users/${userId}/activate` && bearer === 'Bearer admin-access') { approved = true; return json(res, 204, {}) }
  if (url.pathname === `/api/v1/identity/users/${userId}/roles` && bearer === 'Bearer admin-access' && body.role_code === 'reporter') { assigned = true; return json(res, 201, { id: userId }) }
  if (url.pathname === '/api/v1/analytics/overview' && bearer === 'Bearer admin-access') return json(res, 200, { users: { active: 2 }, reports: {}, publications: { published: 1 }, comments: { pending: moderated ? 0 : 1 }, community_reports: { open: 0 } })
  if (url.pathname === '/api/v1/community/moderation/comments' && bearer === 'Bearer admin-access') return json(res, 200, moderated ? [] : [{ id: userId, publication_id: adminId, author_display_name: 'Lecteur', body: 'Un commentaire à approuver', language: 'fr', status: 'pending', version: 1 }])
  if (url.pathname === '/api/v1/community/moderation/reports' && bearer === 'Bearer admin-access') return json(res, 200, [])
  if (url.pathname === `/api/v1/community/moderation/comments/${userId}` && bearer === 'Bearer admin-access' && body.decision === 'approve') { moderated = true; return json(res, 200, { id: userId, status: 'approved' }) }
  if (url.pathname === '/api/v1/audit/events' && bearer === 'Bearer admin-access') return json(res, 200, [{ event_id: userId, domain: 'auth', entity_type: 'user', entity_id: userId, actor_id: adminId, action: 'auth.user_approved', version: null, occurred_at: new Date().toISOString() }])
  if (url.pathname === '/api/v1/auth/logout') return json(res, 204, {})
  return json(res, 404, { detail: 'Not found' })
})

async function port() {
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
  const sitePort = await port()
  const base = `http://localhost:${sitePort}`
  next = spawn(process.execPath, [join(root, 'node_modules', 'next', 'dist', 'bin', 'next'), 'start', '-p', String(sitePort), '-H', 'localhost'], {
    cwd: root, env: { ...process.env, SOUPLAS_API_URL: `http://127.0.0.1:${address.port}`, WEB_SESSION_KEY: randomBytes(32).toString('base64') }, stdio: 'ignore', windowsHide: true,
  })
  for (let i = 0; i < 80; i++) { try { if ((await fetch(base + '/compte/connexion')).ok) break } catch { /* wait */ } await delay(300) }
  const edge = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe'
  browser = await chromium.launch({ headless: true, executablePath: existsSync(edge) ? edge : undefined })
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } })
  await page.goto(base + '/redaction')
  await page.waitForURL('**/compte/connexion')
  await page.getByRole('link', { name: 'Créer un compte' }).click()
  await page.getByLabel('Nom affiché').fill('Lecteur')
  await page.getByLabel('Adresse email').fill('reader@example.test')
  await page.getByLabel(/Mot de passe/).fill(readerPassword)
  await page.getByRole('button', { name: /Créer mon compte/ }).click()
  await page.waitForURL('**/compte/attente')
  await page.goto(base + '/compte/connexion')
  await page.getByLabel('Adresse email').fill('reader@example.test')
  await page.getByLabel('Mot de passe').fill(readerPassword)
  await page.getByRole('button', { name: /Se connecter/ }).click()
  await page.waitForURL('**/compte/acces')
  assert.equal(await page.getByRole('heading', { name: 'Votre compte est prêt.' }).count(), 1)
  await page.goto(base + '/compte/connexion?next=%2Ffr%2Farticles%2Fpublication-de-test-1')
  await page.getByLabel('Adresse email').fill('reader@example.test')
  await page.getByLabel('Mot de passe').fill(readerPassword)
  await page.getByRole('button', { name: /Se connecter/ }).click()
  await page.waitForURL('**/fr/articles/publication-de-test-1')
  const cookie = (await page.context().cookies()).find(item => item.name === 'souplas_session')
  assert(cookie?.httpOnly && cookie.secure && !cookie.value.includes('reader-access'))
  await page.goto(base + '/session/refresh?next=//example.invalid')
  await page.waitForURL('**/compte/acces')
  assert(refreshed && new URL(page.url()).origin === base)
  await page.goto(base + '/compte/connexion')
  await page.getByLabel('Adresse email').fill('admin@example.test')
  await page.getByLabel('Mot de passe').fill('TestPassword123!')
  await page.getByRole('button', { name: /Se connecter/ }).click()
  await page.waitForURL('**/compte/mfa')
  await page.getByLabel('Mot de passe').fill('TestPassword123!')
  await page.getByRole('button', { name: 'Générer la clé' }).click()
  await page.getByText('otpauth://totp/SouPlas:test?secret=TESTONLY').waitFor()
  await page.getByLabel('Code à six chiffres').fill('123456')
  await page.getByRole('button', { name: /Activer la protection/ }).click()
  await page.getByText('test-recovery-one').waitFor()
  await page.getByRole('link', { name: /Continuer vers la rédaction/ }).click()
  await page.waitForURL('**/redaction')
  const artifacts = join(root, 'tests', '.artifacts')
  mkdirSync(artifacts, { recursive: true })
  await page.screenshot({ path: join(artifacts, 'workspace-desktop.png'), fullPage: true })
  await page.setViewportSize({ width: 390, height: 844 })
  await page.screenshot({ path: join(artifacts, 'workspace-mobile.png'), fullPage: true })
  assert((await page.evaluate(() => document.documentElement.scrollWidth)) <= 390)
  await page.setViewportSize({ width: 1280, height: 900 })
  await page.getByRole('link', { name: 'Équipe et rôles' }).first().click()
  await page.getByRole('heading', { name: 'Lecteur' }).waitFor()
  await page.getByRole('button', { name: 'Activer le compte' }).click()
  await page.getByText('Modifications enregistrées.').waitFor()
  assert(approved)
  await page.getByRole('button', { name: 'Attribuer' }).click()
  await page.locator('.role-list .status-pill').filter({ hasText: 'reporter' }).waitFor()
  assert(assigned)
  await page.getByRole('link', { name: 'Administration', exact: true }).click()
  await page.getByRole('heading', { name: 'Administration' }).waitFor()
  await page.getByRole('link', { name: /Modération/ }).last().click()
  await page.getByRole('button', { name: 'Approuver' }).click()
  await page.getByText('Aucun commentaire en attente.').waitFor()
  assert(moderated)
  await page.goto(base + '/redaction/administration/audit')
  await page.getByText('auth.user_approved').waitFor()
  console.log('Workspace smoke passed: signup, admin activation, login, MFA, roles, moderation, audit.')
} finally {
  await browser?.close()
  next?.kill()
  await new Promise(resolve => mock.close(resolve))
}
