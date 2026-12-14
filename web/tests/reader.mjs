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
const publicationId = '00000000-0000-4000-8000-000000000001'
const rootCommentId = '00000000-0000-4000-8000-000000000002'
const ownCommentId = '00000000-0000-4000-8000-000000000003'
const readerId = '00000000-0000-4000-8000-000000000004'
const now = '2026-11-21T12:00:00Z'
const slug = 'article-test'
let ownVersion = 1
let ownStatus = 'pending'
let ownBody = 'Ma réponse en attente'
let reported = false
let replied = false
let sessionValid = true
let liked = false
const json = (res, status, body) => { res.writeHead(status, { 'content-type': 'application/json' }); res.end(JSON.stringify(body)) }

const mock = createServer(async (req, res) => {
  const url = new URL(req.url ?? '/', 'http://localhost')
  const chunks = []
  for await (const chunk of req) chunks.push(chunk)
  const body = chunks.length ? JSON.parse(Buffer.concat(chunks).toString()) : {}
  const bearer = sessionValid && req.headers.authorization === 'Bearer reader-access'
  if (url.pathname === '/api/v1/publications' && req.method === 'GET') return json(res, 200, [{ id: publicationId, language: 'fr', slug, title: 'Un article de test', excerpt: 'Résumé de test.', published_at: now }])
  if (url.pathname === `/api/v1/publications/fr/${slug}`) return json(res, 200, { id: publicationId, language: 'fr', slug, title: 'Un article de test', excerpt: 'Résumé de test.', body: 'Un premier paragraphe.\n\nUn second paragraphe.', published_at: now, media: [] })
  if (url.pathname === `/api/v1/community/publications/${publicationId}/comments` && req.method === 'GET') {
    return json(res, 200, url.searchParams.has('parent_id') ? [] : [{ id: rootCommentId, parent_id: null, version: 2, author_display_name: 'Autre lecteur', body: 'Un commentaire approuvé.', created_at: now }])
  }
  if (url.pathname === `/api/v1/community/publications/${publicationId}/likes` && req.method === 'GET') return json(res, 200, { count: liked ? 1 : 0 })
  if (url.pathname === `/api/v1/community/publications/${publicationId}/likes/me`) {
    if (!bearer) return json(res, 401, { detail: 'Session invalide' })
    if (req.method === 'PUT') liked = true
    if (req.method === 'DELETE') liked = false
    return json(res, 200, { liked })
  }
  if (url.pathname === '/api/v1/auth/login') {
    assert.equal(body.mfa_code, undefined)
    sessionValid = true
    return json(res, 200, { access_token: 'reader-access', refresh_token: 'reader-refresh', expires_in: 900, mfa_required: false })
  }
  if (url.pathname === '/api/v1/auth/register' && req.method === 'POST') {
    assert.equal(body.password, body.confirm_password)
    assert.equal(body.return_to, `/fr/articles/${slug}`)
    return json(res, 202, { message: 'Accepted', email_configured: false })
  }
  if (url.pathname === '/api/v1/auth/forgot-password' && req.method === 'POST') return json(res, 202, { message: 'Accepted', email_configured: false })
  if (url.pathname === '/api/v1/auth/verify-email' && req.method === 'POST') {
    assert.equal(body.token, 'local-reader-verification-token-123456')
    res.writeHead(204).end()
    return
  }
  if (url.pathname === '/api/v1/auth/reset-password' && req.method === 'POST') {
    assert.equal(body.token, 'local-reader-reset-token-1234567890')
    assert.equal(body.password, body.confirm_password)
    res.writeHead(204).end()
    return
  }
  if (url.pathname === '/api/v1/auth/refresh') return json(res, 401, { detail: 'Session expirée' })
  if (url.pathname === '/api/v1/auth/me' && bearer) return json(res, 200, { id: readerId, email: 'reader@example.org', display_name: 'Lecteur', status: 'active', email_verified: true, permissions: ['comments.create', 'comments.read_own', 'comments.update_own', 'comments.delete_own', 'comments.report', 'publications.like'], mfa_enabled: false, mfa_required: false })
  if (url.pathname === '/api/v1/auth/me') return json(res, 401, { detail: 'Session invalide' })
  if (url.pathname === '/api/v1/community/comments/me' && bearer) return json(res, 200, replied ? [{ id: ownCommentId, parent_id: rootCommentId, language: 'fr', body: ownBody, status: ownStatus, version: ownVersion, moderation_reason: null, created_at: now }] : [])
  if (url.pathname === '/api/v1/community/reports/me' && bearer) return json(res, 200, reported ? [{ id: '00000000-0000-4000-8000-000000000005', category: 'spam', reason: 'Contenu indésirable', status: 'open', created_at: now }] : [])
  if (url.pathname === `/api/v1/community/publications/${publicationId}/comments` && req.method === 'POST' && bearer) {
    assert.equal(body.parent_id, rootCommentId)
    assert.equal(body.parent_version, 2)
    assert.equal(body.language, 'fr')
    replied = true
    return json(res, 201, { id: ownCommentId, parent_id: rootCommentId, version: ownVersion, author_display_name: 'Lecteur', body: ownBody, created_at: now })
  }
  if (url.pathname === `/api/v1/community/comments/${rootCommentId}/reports` && req.method === 'POST' && bearer) {
    assert.equal(body.expected_version, 2)
    assert.equal(body.category, 'spam')
    reported = true
    return json(res, 201, { id: '00000000-0000-4000-8000-000000000005' })
  }
  if (url.pathname === `/api/v1/community/comments/${ownCommentId}` && req.method === 'PUT' && bearer) {
    assert.equal(body.expected_version, ownVersion)
    ownBody = body.body
    ownVersion++
    ownStatus = 'pending'
    return json(res, 200, { id: ownCommentId, status: ownStatus, version: ownVersion })
  }
  if (url.pathname === `/api/v1/community/comments/${ownCommentId}` && req.method === 'DELETE' && bearer) {
    assert.equal(body.expected_version, ownVersion)
    ownVersion++
    ownStatus = 'deleted'
    return json(res, 200, { id: ownCommentId, status: ownStatus, version: ownVersion })
  }
  return json(res, 404, { detail: 'Not found' })
})

async function freePort() {
  const server = createServer()
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve))
  const address = server.address()
  assert(address && typeof address !== 'string')
  await new Promise(resolve => server.close(resolve))
  return address.port
}

let next
let browser
try {
  await new Promise(resolve => mock.listen(0, '127.0.0.1', resolve))
  const address = mock.address()
  assert(address && typeof address !== 'string')
  const port = await freePort()
  const base = `http://localhost:${port}`
  next = spawn(process.execPath, [join(root, 'node_modules', 'next', 'dist', 'bin', 'next'), 'start', '-p', String(port), '-H', 'localhost'], {
    cwd: root,
    env: { ...process.env, SOUPLAS_API_URL: `http://127.0.0.1:${address.port}`, WEB_SESSION_KEY: randomBytes(32).toString('base64') },
    stdio: 'ignore', windowsHide: true,
  })
  for (let i = 0; i < 80; i++) { try { if ((await fetch(base + '/compte/connexion')).ok) break } catch { /* wait */ } await delay(300) }
  const edge = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe'
  browser = await chromium.launch({ headless: true, executablePath: existsSync(edge) ? edge : undefined })
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } })
  const errors = []
  page.on('pageerror', error => errors.push(error.message))
  await page.goto(base + '/fr')
  assert.equal(await page.locator('.site-footer').evaluate(element => getComputedStyle(element).backgroundColor), 'rgb(17, 17, 17)')
  assert.equal(await page.locator('.site-footer__nav a').first().evaluate(element => getComputedStyle(element).color), 'rgb(204, 204, 204)')
  assert.equal(await page.getByRole('link', { name: 'Commentaires', exact: true }).count(), 0)
  await page.getByRole('link', { name: 'Connexion', exact: true }).click()
  await page.waitForURL('**/compte/connexion')
  await page.goto(base + '/fr/commentaires')
  await page.getByRole('heading', { name: 'La conversation continue.' }).waitFor()
  await page.screenshot({ path: join(tmpdir(), 'souplas-public-comments.png'), fullPage: true })
  await page.setViewportSize({ width: 390, height: 844 })
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), 'Public comments overflows mobile viewport')
  await page.screenshot({ path: join(tmpdir(), 'souplas-public-comments-mobile.png'), fullPage: true })
  await page.setViewportSize({ width: 1280, height: 900 })
  await page.getByRole('link', { name: /Lire et commenter/ }).click()
  await page.waitForURL(`**/fr/articles/${slug}#comments-heading`)
  await page.goto(`${base}/fr/articles/${slug}`)
  await page.getByRole('heading', { name: 'Un article de test' }).waitFor()
  await page.getByText('Un commentaire approuvé.').waitFor()
  await page.getByRole('button', { name: 'J’aime', exact: true }).waitFor()
  await page.getByRole('link', { name: 'Facebook' }).waitFor()
  assert.match(await page.getByRole('link', { name: 'Facebook' }).getAttribute('href'), /sharer\.php\?u=/)
  await page.goto(`${base}/compte/connexion?next=${encodeURIComponent(`/fr/articles/${slug}`)}`)
  await page.getByRole('link', { name: 'Créer un compte' }).click()
  await page.waitForURL(/\/compte\/inscription\?next=/)
  assert.equal(await page.getByLabel('Nom complet').count(), 1)
  await page.getByLabel('Nom complet').fill('Lecteur Exemple')
  await page.getByLabel('Adresse email').fill('reader@example.org')
  await page.locator('input[name="password"]').fill('Reader password 1234')
  await page.getByLabel('Confirmer le mot de passe').fill('Different password 1234')
  await page.getByRole('button', { name: /Créer mon compte/ }).click()
  await page.getByRole('alert').getByText('Les mots de passe ne correspondent pas.').waitFor()
  await page.getByLabel('Nom complet').fill('Lecteur Exemple')
  await page.getByLabel('Adresse email').fill('reader@example.org')
  await page.locator('input[name="password"]').fill('Reader password 1234')
  await page.getByLabel('Confirmer le mot de passe').fill('Reader password 1234')
  await page.getByRole('button', { name: /Créer mon compte/ }).click()
  await page.waitForURL(/\/compte\/connexion\?next=.*inscription=1/)
  await page.getByRole('status').getByText(/vous pouvez vous connecter/).waitFor()
  await page.getByLabel('Adresse email').fill('reader@example.org')
  await page.getByLabel('Mot de passe').fill('Reader password 1234')
  await page.getByRole('button', { name: /Se connecter/ }).click()
  await page.waitForURL(`**/fr/articles/${slug}`)
  await page.getByRole('button', { name: 'J’aime', exact: true }).click()
  await page.getByRole('button', { name: 'J’aime déjà' }).waitFor()
  assert(liked)
  await page.getByRole('button', { name: 'J’aime déjà' }).click()
  await page.getByRole('button', { name: 'J’aime', exact: true }).waitFor()
  assert(!liked)

  const reply = page.locator('details').filter({ has: page.locator('summary', { hasText: 'Répondre' }) })
  await reply.locator('summary').click()
  await reply.getByRole('textbox', { name: 'Votre commentaire' }).fill(ownBody)
  await reply.getByRole('button', { name: 'Publier la réponse' }).click()
  await page.getByRole('status').getByText('Commentaire publié.').waitFor()
  assert(replied)

  const report = page.locator('details').filter({ has: page.locator('summary', { hasText: 'Signaler' }) }).first()
  await report.locator('summary').click()
  await report.getByRole('textbox', { name: 'Motif du signalement' }).fill('Contenu indésirable')
  await report.getByRole('button', { name: 'Envoyer le signalement' }).click()
  await page.getByRole('status').getByText('Signalement reçu.').waitFor()
  assert(reported)
  await page.screenshot({ path: join(tmpdir(), 'souplas-reader-article.png'), fullPage: false })

  await page.getByRole('link', { name: 'Suivre mes commentaires' }).click()
  await page.waitForURL('**/compte/commentaires')
  await page.getByRole('heading', { name: 'Mes commentaires' }).waitFor()
  await page.getByRole('paragraph').filter({ hasText: 'Ma réponse en attente' }).waitFor()
  await page.getByText('Contenu indésirable').waitFor()
  await page.locator('summary', { hasText: 'Modifier' }).click()
  await page.getByRole('textbox', { name: 'Texte' }).fill('Ma réponse corrigée')
  await page.getByRole('button', { name: 'Enregistrer pour modération' }).click()
  await page.waitForURL(/result=updated/)
  await page.getByRole('paragraph').filter({ hasText: 'Ma réponse corrigée' }).waitFor()
  await page.getByRole('button', { name: 'Retirer ce commentaire' }).click()
  await page.waitForURL(/result=deleted/)
  await page.getByText('Retiré', { exact: true }).waitFor()
  assert.equal(await page.getByRole('button', { name: 'Retirer ce commentaire' }).count(), 0)
  sessionValid = false
  await page.goto(`${base}/compte/connexion?next=${encodeURIComponent('/compte/commentaires')}`)
  await page.getByLabel('Adresse email').fill('reader@example.org')
  await page.getByLabel('Mot de passe').fill('Reader password 1234')
  await page.getByRole('button', { name: /Se connecter/ }).click()
  await page.waitForURL('**/compte/commentaires')
  await page.getByRole('heading', { name: 'Mes commentaires' }).waitFor()
  await page.screenshot({ path: join(tmpdir(), 'souplas-reader-account.png'), fullPage: false })
  await page.setViewportSize({ width: 390, height: 844 })
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), 'Reader account overflows mobile viewport')
  await page.screenshot({ path: join(tmpdir(), 'souplas-reader-account-mobile.png'), fullPage: false })
  await page.goto(base + '/compte/mot-de-passe')
  await page.getByLabel('Adresse email').fill('reader@example.org')
  await page.getByRole('button', { name: /Envoyer les instructions/ }).click()
  await page.waitForURL(/\/compte\/mot-de-passe\?smtp=0/)
  await page.getByRole('alert').getByText(/service email n’est pas encore configuré/).waitFor()
  await page.goto(base + '/compte/reinitialisation#token=local-reader-reset-token-1234567890')
  await page.waitForFunction(() => document.querySelector('input[name="token"]')?.value === 'local-reader-reset-token-1234567890')
  assert.equal(await page.getByLabel('Jeton de réinitialisation').inputValue(), 'local-reader-reset-token-1234567890')
  await page.getByLabel('Nouveau mot de passe', { exact: true }).fill('New reader password 1234')
  await page.getByLabel('Confirmer le nouveau mot de passe').fill('New reader password 1234')
  await page.getByRole('button', { name: /Enregistrer/ }).click()
  await page.waitForURL(/\/compte\/connexion\?reinitialise=1/)
  assert.equal(await page.getByLabel('Code de double authentification').count(), 0)
  assert.deepEqual(errors, [])
  console.log('Reader test passed: signup, password login, article return, password reset, comments, and no page errors.')
  console.log(`Screenshots: ${join(tmpdir(), 'souplas-reader-article.png')}, ${join(tmpdir(), 'souplas-reader-account.png')}, ${join(tmpdir(), 'souplas-reader-account-mobile.png')}`)
} finally {
  await browser?.close()
  next?.kill()
  mock.closeAllConnections()
  await new Promise(resolve => mock.close(resolve))
}
