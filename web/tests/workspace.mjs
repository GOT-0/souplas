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
const userId = '00000000-0000-4000-8000-000000000012'
const adminId = '00000000-0000-4000-8000-000000000013'
const editorId = '00000000-0000-4000-8000-000000000014'
const proposalId = '00000000-0000-4000-8000-000000000015'
const articleId = '00000000-0000-4000-8000-000000000016'
const articleTitle = 'Lekòl yo relouvri'
const articleEndpoint = '/api/v1/editorial/publications'
let article
const withdrawals = []
let homepageSelection = { version: 1, publication_ids: [] }
const readerPassword = ' TestPassword123! '
let assigned = false
let moderated = false
let refreshed = false
let reportSessionRefreshed = false
let publicationSessionRefreshed = false
let publicationMeExpired = false
let publicationReviewRequested = false
let publicationPublished = false
let publicationReopened = false
let proposalAccepted = false
let forceEditorialConflict = false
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
    const superAdmin = body.email === 'super@example.test'
    const editor = body.email === 'editor@example.test'
    const expiring = body.email === 'expiring@example.test'
    const publishing = body.email === 'publishing@example.test'
    return json(res, 200, { access_token: publishing ? 'publishing-access' : expiring ? 'expiring-access' : superAdmin ? 'super-access' : admin ? 'admin-access' : editor ? 'editor-access' : 'reader-access', refresh_token: publishing ? 'publishing-refresh' : expiring ? 'expiring-refresh' : superAdmin ? 'super-refresh' : admin ? 'admin-refresh' : editor ? 'editor-refresh' : 'reader-refresh', expires_in: 900, mfa_required: false })
  }
  if (url.pathname === '/api/v1/auth/refresh' && body.refresh_token === 'reader-refresh') {
    refreshed = true
    return json(res, 200, { access_token: 'reader-access-2', refresh_token: 'reader-refresh-2', expires_in: 900, mfa_required: false })
  }
  if (url.pathname === '/api/v1/auth/refresh' && body.refresh_token === 'expiring-refresh') {
    reportSessionRefreshed = true
    return json(res, 200, { access_token: 'expiring-access-2', refresh_token: 'expiring-refresh-2', expires_in: 900, mfa_required: false })
  }
  if (url.pathname === '/api/v1/auth/refresh' && body.refresh_token === 'publishing-refresh') {
    publicationSessionRefreshed = true
    return json(res, 200, { access_token: 'publishing-access-2', refresh_token: 'publishing-refresh-2', expires_in: 900, mfa_required: false })
  }
  if (url.pathname === '/api/v1/auth/me') {
    if (bearer === 'Bearer reader-access' || bearer === 'Bearer reader-access-2') return json(res, 200, { id: userId, email: 'reader@example.test', display_name: 'Lecteur', status: 'active', email_verified: true, permissions: ['profile.read_own'], mfa_enabled: false, mfa_required: false })
    if (bearer === 'Bearer admin-access') return json(res, 200, { id: adminId, email: 'admin@example.test', display_name: 'Admin', status: 'active', email_verified: true, permissions: ['profile.read_own', 'users.read', 'users.activate', 'roles.assign', 'roles.revoke', 'analytics.read', 'comments.moderate', 'audit.read', 'publications.read', 'publications.request_withdrawal', 'homepage.manage'], mfa_enabled: false, mfa_required: false })
    if (bearer === 'Bearer editor-access') return json(res, 200, { id: editorId, email: 'editor@example.test', display_name: 'Éditeur', status: 'active', email_verified: true, permissions: ['profile.read_own', 'reporting.read_all', 'reporting.manage'], mfa_enabled: false, mfa_required: false })
    if (bearer === 'Bearer expiring-access' || bearer === 'Bearer expiring-access-2') return json(res, 200, { id: userId, email: 'expiring@example.test', display_name: 'Reporter', status: 'active', email_verified: true, permissions: ['reporting.propose', 'reporting.read_own', 'reporting.write_own'], mfa_enabled: false, mfa_required: false })
    if (bearer === 'Bearer publishing-access' && publicationMeExpired) return json(res, 401, { detail: 'Session expirée' })
    if (bearer === 'Bearer publishing-access' || bearer === 'Bearer publishing-access-2') return json(res, 200, { id: editorId, email: 'publishing@example.test', display_name: 'Éditeur', status: 'active', email_verified: true, permissions: ['publications.read', 'publications.write', 'publications.submit', 'publications.reopen'], mfa_enabled: false, mfa_required: false })
    if (bearer === 'Bearer super-access') return json(res, 200, { id: adminId, email: 'super@example.test', display_name: 'Super admin', status: 'active', email_verified: true, permissions: ['profile.read_own', 'users.read', 'roles.assign', 'roles.revoke', 'reporting.read_all', 'reporting.manage', 'super_admin.manage', 'publications.read', 'publications.request_withdrawal', 'publications.withdraw'], mfa_enabled: false, mfa_required: false })
    return json(res, 401, { detail: 'Identifiants ou session invalides.' })
  }
  if (url.pathname === '/api/v1/editorial/homepage-selection' && bearer === 'Bearer admin-access') {
    if (req.method === 'PUT') {
      if (body.expected_version !== homepageSelection.version) return json(res, 409, { detail: 'Version changed' })
      homepageSelection = { version: homepageSelection.version + 1, publication_ids: body.publication_ids }
    }
    return json(res, 200, homepageSelection)
  }
  if (url.pathname === '/api/v1/publications/search') {
    const items = article && url.searchParams.get('language') === 'fr' && article.title.toLowerCase().includes((url.searchParams.get('q') ?? '').toLowerCase())
      ? [{ id: articleId, title: article.title, language: 'fr' }] : []
    return json(res, 200, { items, total: items.length, limit: 100, offset: 0 })
  }
  if (['Bearer admin-access', 'Bearer super-access'].includes(bearer) && article) {
    if (url.pathname === '/api/v1/editorial/withdrawal-requests') {
      const state = url.searchParams.get('status')
      return json(res, 200, withdrawals.filter(item => !state || item.status === state).map(item => ({ ...item, publication_title: article.title })))
    }
    if (url.pathname === articleEndpoint && req.method === 'GET') {
      return json(res, 200, url.searchParams.get('status') === 'withdrawn' && article.status !== 'withdrawn' ? [] : [article])
    }
    if (url.pathname === `${articleEndpoint}/${articleId}`) return json(res, 200, article)
    if ([`${articleEndpoint}/${articleId}/revisions`, `${articleEndpoint}/${articleId}/events`].includes(url.pathname)) return json(res, 200, [])
    if (url.pathname === `${articleEndpoint}/${articleId}/withdrawal-requests` && req.method === 'POST') {
      assert.equal(bearer, 'Bearer admin-access')
      assert.equal(body.expected_version, article.version)
      assert.equal(withdrawals.some(item => item.status === 'pending'), false)
      withdrawals.unshift({ id: body.request_id, publication_id: articleId, public_version: article.published_version, requested_at: new Date().toISOString(), status: 'pending', reason: body.reason })
      return json(res, 201, withdrawals[0])
    }
    if (url.pathname.endsWith('/decision') && req.method === 'POST') {
      assert.equal(bearer, 'Bearer super-access')
      assert.equal(body.expected_version, article.version)
      const request = withdrawals.find(item => url.pathname.includes(item.id))
      assert(request && request.status === 'pending')
      Object.assign(request, { status: body.decision === 'accept' ? 'accepted' : 'refused', decision_reason: body.reason, decided_at: new Date().toISOString(), decision_public_version: article.published_version })
      if (body.decision === 'accept') {
        Object.assign(article, { status: 'withdrawn', published_version: null, version: article.version + 1 })
      }
      return json(res, 200, request)
    }
  }
  if (bearer === 'Bearer publishing-access' && url.pathname === articleEndpoint) {
    if (req.method === 'GET') return json(res, 200, article ? [article] : [])
    assert.equal(req.method, 'POST')
    assert.deepEqual(body, { language: 'ht', title: articleTitle })
    article = {
      id: articleId, source_report_id: null, source_report_version: null, created_by: editorId,
      original_language: 'ht', title: articleTitle, status: 'draft', version: 1, submitted_by: null,
      published_version: null, languages: ['ht'], geographic_scope: null, category: null,
      geography_needs_review: false, topics: [], media: [],
      translations: [{ language: 'ht', slug: 'lekol-yo-relouvri', title: articleTitle, excerpt: '', body: '' }],
    }
    return json(res, 201, article)
  }
  if (bearer === 'Bearer publishing-access' && article && url.pathname.startsWith(`${articleEndpoint}/${articleId}`)) {
    const action = url.pathname.slice(`${articleEndpoint}/${articleId}`.length)
    if (!action && req.method === 'GET') return json(res, 200, article)
    if (['/revisions', '/events'].includes(action)) return json(res, 200, [])
    if (forceEditorialConflict && action === '/translations/ht') { forceEditorialConflict = false; return json(res, 409, { detail: 'La version a changé.' }) }
    assert.equal(body.expected_version, article.version)
    if (action === '/translations/ht' && req.method === 'PUT') {
      const { slug, title, excerpt, body: text } = body
      const next = { language: 'ht', slug, title, excerpt, body: text, body_document: body.body_document, public_references: body.public_references, references_document: body.references_document }
      if (JSON.stringify(article.translations[0]) === JSON.stringify(next)) return json(res, 200, article)
      article.translations = [next]
      article.title = title
    } else if (action === '/taxonomy' && req.method === 'PUT') {
      assert.equal(body.geographic_scope, 'national')
      assert.equal(body.category, 'education')
      Object.assign(article, { geographic_scope: 'national', category: 'education', country_code: 'HT' })
    } else if (action === '/signature' && req.method === 'PUT') {
      assert.equal(body.reason, 'Choix de signature pour le test')
      article.signature = body.signature
    } else if (action === '/submit' && req.method === 'POST') {
      article.status = 'submitted'
      article.submitted_by = editorId
    } else {
      return json(res, 404, {})
    }
    article.version += 1
    return json(res, 200, article)
  }
  if (url.pathname === `/api/v1/editorial/publications/${proposalId}` && bearer === 'Bearer publishing-access') return json(res, 401, { detail: 'Session expirée' })
  if (url.pathname === `/api/v1/editorial/publications/${proposalId}` && req.method === 'GET' && bearer === 'Bearer publishing-access-2') return json(res, 200, { id: proposalId, source_report_id: proposalId, created_by: editorId, submitted_by: null, status: publicationReopened ? 'draft' : publicationPublished ? 'published' : publicationReviewRequested ? 'changes_requested' : 'draft', version: publicationReopened ? 4 : publicationPublished ? 3 : publicationReviewRequested ? 2 : 1, published_version: publicationPublished ? 2 : null, languages: ['fr'], geographic_scope: 'regional', country_code: 'HT', department_code: 'HT-OU', category: 'education', topics: ['culture'], geography_needs_review: false, translations: [{ language: 'fr', slug: 'demo-lucioles', title: 'Bibliothèque des Lucioles', excerpt: 'Un scénario fictif.', body: 'Article fictif.' }], media: [] })
  if (url.pathname === `/api/v1/editorial/publications/${proposalId}/reopen` && req.method === 'POST' && bearer === 'Bearer publishing-access-2') { assert.equal(body.expected_version, 3); assert.equal(body.reason, 'Test de correction après publication'); assert.equal(req.headers['x-forwarded-for'], '203.0.113.12'); publicationReopened = true; return json(res, 200, { id: proposalId, status: 'draft', version: 4, published_version: 2 }) }
  if (url.pathname === `/api/v1/editorial/publications/${proposalId}/revisions` && bearer === 'Bearer publishing-access-2') return json(res, 200, [])
  if (url.pathname === `/api/v1/editorial/publications/${proposalId}/events` && bearer === 'Bearer publishing-access-2') return json(res, 200, publicationReviewRequested && url.searchParams.get('limit') === '1' ? [{ version: 2, actor_id: adminId, action: 'publication.changes_requested', details: { reason: 'Précisez que les images sont illustratives.' }, occurred_at: '2026-11-29T12:00:00Z' }] : [])
  if (url.pathname === '/api/v1/publications/geography/countries') return json(res, 200, [{ code: 'HT', name: 'Haïti', continent: 'NA' }])
  if (url.pathname === '/api/v1/publications/geography/departments') return json(res, 200, [{ code: 'HT-OU', name: 'Ouest' }])
  if (url.pathname === '/api/v1/reporting/reports' && bearer === 'Bearer expiring-access') return json(res, 401, { detail: 'Session expirée' })
  if (url.pathname === '/api/v1/reporting/reports' && bearer === 'Bearer expiring-access-2') return json(res, 200, [{ id: proposalId, proposal_id: proposalId, created_by: userId, title: 'Rapport de test', language: 'fr', status: 'changes_requested', version: 3 }])
  if (url.pathname === `/api/v1/reporting/reports/${proposalId}` && bearer === 'Bearer expiring-access-2') return json(res, 200, { id: proposalId, proposal_id: proposalId, created_by: userId, title: 'Rapport de test', body: 'Texte fictif du rapport.', language: 'fr', status: 'changes_requested', version: 3, sources: [{ label: 'Scénario fictif', url: null, notes: null }] })
  if (url.pathname === `/api/v1/reporting/proposals/${proposalId}/events` && bearer === 'Bearer expiring-access-2') return json(res, 200, [{ id: userId, actor_id: editorId, action: 'report.changes_requested', details: { report_id: proposalId, version: 3, reason: 'Précisez le choix des livres.' }, occurred_at: '2026-11-29T12:00:00Z' }])
  if (url.pathname === '/api/v1/reporting/proposals' && ['Bearer editor-access', 'Bearer super-access'].includes(bearer)) return json(res, 200, [{ id: proposalId, author_id: adminId, title: 'Sujet à relire', summary: 'Proposition de test', location: null, status: proposalAccepted ? 'accepted' : 'submitted', version: proposalAccepted ? 3 : 2 }])
  if (url.pathname === `/api/v1/reporting/proposals/${proposalId}` && ['Bearer admin-access', 'Bearer editor-access', 'Bearer super-access'].includes(bearer)) return json(res, 200, { id: proposalId, author_id: adminId, title: 'Sujet à relire', summary: 'Proposition de test', location: null, status: proposalAccepted ? 'accepted' : 'submitted', version: proposalAccepted ? 3 : 2 })
  if (url.pathname === '/api/v1/reporting/reporters' && ['Bearer editor-access', 'Bearer super-access'].includes(bearer)) return json(res, 200, [{ user_id: adminId, display_name: 'Admin' }])
  if (url.pathname === `/api/v1/reporting/proposals/${proposalId}/decision` && bearer === 'Bearer editor-access' && body.decision === 'accept') { assert.equal(body.reporter_id, adminId); proposalAccepted = true; return json(res, 200, { id: proposalId, status: 'accepted', version: 3 }) }
  if (url.pathname === '/api/v1/identity/users' && ['Bearer admin-access', 'Bearer super-access'].includes(bearer)) return json(res, 200, [{ id: userId, email: 'reader@example.test', display_name: 'Lecteur', status: 'active', email_verified: false, admin_approved: false, roles: assigned ? ['reader', 'reporter'] : ['reader'] }])
  if (url.pathname === `/api/v1/identity/users/${userId}/roles` && bearer === 'Bearer admin-access' && body.role_code === 'reporter') { assigned = true; return json(res, 201, { id: userId }) }
  if (url.pathname === '/api/v1/analytics/overview' && bearer === 'Bearer admin-access') return json(res, 200, { users: { active: 2 }, reports: {}, publications: { published: 1 }, comments: { pending: moderated ? 0 : 1 }, community_reports: { open: 0 } })
  if (url.pathname === '/api/v1/community/moderation/comments' && bearer === 'Bearer admin-access') return json(res, 200, moderated ? [] : [{ id: userId, publication_id: adminId, author_display_name: 'Lecteur', body: 'Un commentaire à approuver', language: 'fr', status: 'pending', version: 1 }])
  if (url.pathname === '/api/v1/community/moderation/reports' && bearer === 'Bearer admin-access') return json(res, 200, [])
  if (url.pathname === `/api/v1/community/moderation/comments/${userId}` && bearer === 'Bearer admin-access' && body.decision === 'approve') { moderated = true; return json(res, 200, { id: userId, status: 'approved' }) }
  if (url.pathname === '/api/v1/audit/events' && bearer === 'Bearer admin-access') return json(res, 200, [{ event_id: userId, domain: 'auth', entity_type: 'user', entity_id: userId, actor_id: adminId, action: 'auth.role_assigned', version: null, occurred_at: new Date().toISOString() }])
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
    cwd: root, env: { ...process.env, SOUPLAS_API_URL: `http://127.0.0.1:${address.port}`, SOUPLAS_PUBLIC_BASE_URL: base, WEB_SESSION_KEY: randomBytes(32).toString('base64'), SOUPLAS_TRUST_PROXY_HEADERS: '1' }, stdio: 'ignore', windowsHide: true,
  })
  for (let i = 0; i < 80; i++) { try { if ((await fetch(base + '/compte/connexion')).ok) break } catch { /* wait */ } await delay(300) }
  const edge = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe'
  browser = await chromium.launch({ headless: true, executablePath: existsSync(edge) ? edge : undefined })
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } })
  await page.goto(base + '/redaction')
  await page.waitForURL('**/compte/connexion')
  await page.locator('.private-brand img').evaluate(image => image.decode())
  await page.screenshot({ path: join(tmpdir(), 'souplas-login.png'), fullPage: true })
  await page.setViewportSize({ width: 390, height: 844 })
  assert((await page.evaluate(() => document.documentElement.scrollWidth)) <= 390)
  await page.screenshot({ path: join(tmpdir(), 'souplas-login-mobile.png'), fullPage: true })
  await page.setViewportSize({ width: 1280, height: 900 })
  await page.getByRole('link', { name: 'Créer un compte' }).click()
  await page.getByLabel('Nom complet').fill('Lecteur')
  await page.getByLabel('Adresse email').fill('reader@example.test')
  await page.getByLabel(/Mot de passe/).fill(readerPassword)
  await page.getByLabel('Confirmer le mot de passe').fill(readerPassword)
  await page.getByRole('button', { name: /Créer mon compte/ }).click()
  await page.waitForURL(/\/compte\/connexion\?inscription=1/)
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
  await page.waitForURL('**/redaction')
  await page.goto(base + '/redaction/propositions')
  await page.getByRole('alert').getByText('Accès refusé à la liste des propositions.').waitFor()
  await page.goto(base + '/redaction')
  await page.screenshot({ path: join(tmpdir(), 'souplas-workspace-desktop.png'), fullPage: true })
  await page.setViewportSize({ width: 390, height: 844 })
  await page.screenshot({ path: join(tmpdir(), 'souplas-workspace-mobile.png'), fullPage: true })
  assert((await page.evaluate(() => document.documentElement.scrollWidth)) <= 390)
  await page.setViewportSize({ width: 1280, height: 900 })
  await page.getByRole('link', { name: 'Équipe et rôles' }).first().click()
  await page.getByRole('heading', { name: 'Lecteur' }).waitFor()
  await page.getByRole('button', { name: 'Attribuer' }).click()
  await page.locator('.role-list .status-pill').filter({ hasText: 'reporter' }).waitFor()
  assert(assigned)
  await page.getByRole('link', { name: 'Administration', exact: true }).click()
  await page.getByRole('heading', { name: 'Administration' }).waitFor()
  await page.screenshot({ path: join(tmpdir(), 'souplas-administration.png'), fullPage: true })
  await page.setViewportSize({ width: 390, height: 844 })
  assert((await page.evaluate(() => document.documentElement.scrollWidth)) <= 390)
  await page.screenshot({ path: join(tmpdir(), 'souplas-administration-mobile.png'), fullPage: true })
  await page.setViewportSize({ width: 1280, height: 900 })
  await page.getByRole('link', { name: /Modération/ }).last().click()
  await page.getByRole('button', { name: 'Approuver' }).click()
  await page.getByRole('status').getByText('Modifications enregistrées.').waitFor()
  assert.equal(await page.getByRole('heading', { name: /Anciens commentaires en attente/ }).count(), 0)
  assert(moderated)
  await page.goto(base + '/redaction/administration/audit')
  await page.getByText('auth.role_assigned').waitFor()
  await page.goto(base + `/redaction/propositions/${proposalId}`)
  await page.getByRole('heading', { name: 'Validation indépendante' }).waitFor()
  assert.equal(await page.getByRole('heading', { name: 'Décision' }).count(), 0)

  const superPage = await browser.newPage({ viewport: { width: 1280, height: 900 } })
  await superPage.goto(base + '/compte/connexion')
  await superPage.getByLabel('Adresse email').fill('super@example.test')
  await superPage.getByLabel('Mot de passe').fill('TestPassword123!')
  await superPage.getByRole('button', { name: /Se connecter/ }).click()
  await superPage.waitForURL('**/redaction')
  await superPage.goto(base + `/redaction/propositions/${proposalId}`)
  await superPage.getByRole('heading', { name: 'Décision' }).waitFor()
  assert.equal(await superPage.getByRole('heading', { name: 'Validation indépendante' }).count(), 0)
  await superPage.goto(base + '/redaction/equipe')
  assert.equal(await superPage.getByLabel('Rôle à attribuer à Lecteur').locator('option[value="super_admin"]').count(), 1)

  const editorPage = await browser.newPage({ viewport: { width: 1280, height: 900 } })
  await editorPage.goto(base + '/compte/connexion')
  await editorPage.getByLabel('Adresse email').fill('editor@example.test')
  await editorPage.getByLabel('Mot de passe').fill('TestPassword123!')
  await editorPage.getByRole('button', { name: /Se connecter/ }).click()
  await editorPage.waitForURL('**/redaction')
  await editorPage.getByRole('link', { name: 'Propositions' }).click()
  await editorPage.getByRole('link', { name: 'Sujet à relire' }).waitFor()
  await editorPage.goto(base + `/redaction/propositions/${proposalId}`)
  await editorPage.getByRole('heading', { name: 'Décision' }).waitFor()
  await editorPage.getByLabel('Reporter').selectOption(adminId)
  await editorPage.getByRole('button', { name: /Accepter le sujet/ }).click()
  await editorPage.getByText('Sujet / accepted').waitFor()
  assert(proposalAccepted)
  const expiringPage = await browser.newPage({ viewport: { width: 1280, height: 900 } })
  await expiringPage.goto(base + '/compte/connexion')
  await expiringPage.getByLabel('Adresse email').fill('expiring@example.test')
  await expiringPage.getByLabel('Mot de passe').fill('TestPassword123!')
  await expiringPage.getByRole('button', { name: /Se connecter/ }).click()
  await expiringPage.waitForURL('**/redaction')
  assert.equal(await expiringPage.getByRole('link', { name: 'Nouvel article' }).count(), 0)
  await expiringPage.goto(base + '/redaction/publications/nouvelle')
  assert.equal(await expiringPage.getByRole('button', { name: 'Créer le brouillon' }).count(), 0)
  await expiringPage.goto(base + '/redaction/rapports')
  await expiringPage.getByRole('link', { name: 'Rapport de test' }).waitFor()
  await expiringPage.screenshot({ path: join(tmpdir(), 'souplas-report-session-refresh.png') })
  assert(reportSessionRefreshed)
  assert(new URL(expiringPage.url()).pathname === '/redaction/rapports')
  await expiringPage.getByRole('link', { name: 'Rapport de test' }).click()
  await expiringPage.getByRole('heading', { name: 'Modifications demandées' }).waitFor()
  await expiringPage.getByText('Précisez le choix des livres.').waitFor()
  await expiringPage.screenshot({ path: join(tmpdir(), 'souplas-report-review-request.png') })
  const publishingPage = await browser.newPage({ viewport: { width: 1280, height: 900 } })
  await publishingPage.goto(base + '/compte/connexion')
  await publishingPage.getByLabel('Adresse email').fill('publishing@example.test')
  await publishingPage.getByLabel('Mot de passe').fill('TestPassword123!')
  await publishingPage.getByRole('button', { name: /Se connecter/ }).click()
  await publishingPage.waitForURL('**/redaction')
  await publishingPage.getByRole('heading', { name: /Bonjour/ }).waitFor()
  const articlePageErrors = []
  publishingPage.on('pageerror', error => articlePageErrors.push(error.message))
  await publishingPage.getByRole('link', { name: 'Nouvel article' }).click()
  await publishingPage.getByRole('heading', { name: 'Nouvel article' }).waitFor()
  await publishingPage.screenshot({ path: join(tmpdir(), 'souplas-nouvel-article-desktop.png') })
  await publishingPage.setViewportSize({ width: 390, height: 844 })
  assert((await publishingPage.evaluate(() => document.documentElement.scrollWidth)) <= 390)
  await publishingPage.screenshot({ path: join(tmpdir(), 'souplas-nouvel-article-mobile.png') })
  await publishingPage.getByLabel('Titre de travail').fill(articleTitle)
  await publishingPage.getByLabel('Langue originale').selectOption('ht')
  await publishingPage.getByRole('button', { name: 'Créer le brouillon' }).click()
  await publishingPage.waitForURL(url => url.pathname === `/redaction/publications/${articleId}`)
  await publishingPage.getByRole('heading', { name: articleTitle }).waitFor()
  const submitArticle = publishingPage.getByRole('button', { name: /Soumettre l’article/ })
  const translation = publishingPage.locator('.translation-block')
  assert(await submitArticle.isDisabled())
  await translation.getByLabel('Résumé').fill('Elèv yo tounen nan klas.')
  await translation.getByRole('button', { name: 'Enregistrer cette version' }).click()
  await publishingPage.getByText('Version 2 · HT', { exact: true }).waitFor()
  await publishingPage.getByRole('link', { name: /← Publications/ }).click()
  await publishingPage.getByRole('link', { name: new RegExp(articleTitle) }).click()
  assert.equal(await translation.getByLabel('Résumé').inputValue(), 'Elèv yo tounen nan klas.')
  assert(await submitArticle.isDisabled())
  await publishingPage.getByLabel('Périmètre géographique').selectOption('national')
  await publishingPage.getByLabel('Rubrique principale').selectOption('education')
  await publishingPage.getByRole('button', { name: 'Enregistrer le classement' }).click()
  await publishingPage.getByText('Version 3 · HT', { exact: true }).waitFor()
  assert(await submitArticle.isDisabled())
  await translation.getByLabel('Article', { exact: true }).fill('Kou yo ap rekòmanse lendi maten.')
  await translation.getByLabel('Article', { exact: true }).press('Control+a')
  await translation.getByRole('group', { name: 'Mise en forme : Article', exact: true }).getByRole('button', { name: 'Gras', exact: true }).click()
  await translation.getByRole('textbox', { name: 'Sources, crédits et références', exact: true }).fill('Travail original fictif de la rédaction.')
  await translation.getByRole('textbox', { name: 'Sources, crédits et références', exact: true }).press('Control+a')
  const referenceTools = translation.getByRole('group', { name: 'Mise en forme : Sources, crédits et références', exact: true })
  await referenceTools.getByRole('button', { name: 'Lien', exact: true }).click()
  await translation.getByLabel('Adresse du lien').fill('https://example.org/reference')
  await translation.getByRole('button', { name: 'Appliquer le lien' }).click()
  await translation.getByRole('button', { name: 'Enregistrer cette version' }).click()
  await publishingPage.waitForFunction(() => ![...document.querySelectorAll('button')].find(button => button.textContent.includes('Soumettre l’article'))?.disabled)
  assert.equal(article.translations[0].public_references, 'Travail original fictif de la rédaction.')
  await translation.getByRole('button', { name: 'Prévisualiser', exact: true }).click()
  await translation.locator('.editor-preview strong').getByText('Kou yo ap rekòmanse lendi maten.', { exact: true }).waitFor()
  assert.equal(await translation.locator('.editor-preview a').getAttribute('href'), 'https://example.org/reference')
  await publishingPage.screenshot({ path: join(tmpdir(), 'souplas-rich-editor-preview-mobile.png'), fullPage: true })
  assert((await publishingPage.evaluate(() => document.documentElement.scrollWidth)) <= 390)
  await publishingPage.getByLabel('Signature publique').fill('Rédaction SouPlas')
  await publishingPage.getByLabel('Motif du changement', { exact: true }).fill('Choix de signature pour le test')
  const signatureVersion = article.version + 1
  await publishingPage.getByRole('button', { name: 'Enregistrer la signature' }).click()
  await publishingPage.getByText(`Version ${signatureVersion} · HT`, { exact: true }).waitFor()
  assert.equal(await publishingPage.getByLabel('Signature publique').inputValue(), 'Rédaction SouPlas')
  assert.equal(article.signature, 'Rédaction SouPlas')
  // Simulate a concurrent editor; keep and explicitly reapply the local draft.
  article.version += 1
  article.translations[0].body = 'Version concurrente du serveur'
  article.translations[0].body_document = { type: 'doc', content: [{ type: 'paragraph', content: [{ type: 'text', text: 'Version concurrente du serveur' }] }] }
  forceEditorialConflict = true
  await translation.getByLabel('Article', { exact: true }).fill('Ma saisie concurrente conservée')
  await translation.getByText('Conflit de version.', { exact: false }).waitFor()
  assert.equal(await translation.getByLabel('Article', { exact: true }).innerText(), 'Ma saisie concurrente conservée')
  await translation.getByRole('button', { name: 'Comparer avec le serveur' }).click()
  await translation.locator('.editor-comparison').getByText('Version concurrente du serveur', { exact: true }).waitFor()
  await translation.getByRole('button', { name: 'Réappliquer ma saisie sur cette version' }).click()
  for (let i = 0; i < 60 && article.translations[0].body !== 'Ma saisie concurrente conservée'; i++) await delay(150)
  assert.equal(article.translations[0].body, 'Ma saisie concurrente conservée')
  await publishingPage.getByText(`Version ${article.version} · HT`, { exact: true }).waitFor()
  const articleInput = translation.getByLabel('Article', { exact: true })
  await articleInput.press('Control+End')
  await articleInput.pressSequentially(' Essai annuler')
  const bodyTools = translation.getByRole('group', { name: 'Mise en forme : Article', exact: true })
  await bodyTools.getByRole('button', { name: 'Annuler', exact: true }).click()
  assert(!(await articleInput.innerText()).includes('Essai annuler'))
  await bodyTools.getByRole('button', { name: 'Rétablir', exact: true }).click()
  assert((await articleInput.innerText()).includes('Essai annuler'))
  // A transport failure keeps the draft in the tab; reload and recover it explicitly.
  await publishingPage.context().setOffline(true)
  await articleInput.fill('Copie après coupure réseau')
  await translation.getByText('Connexion interrompue.', { exact: false }).waitFor()
  await publishingPage.context().setOffline(false)
  publishingPage.once('dialog', dialog => dialog.accept())
  await publishingPage.reload()
  await translation.getByText('Une copie de saisie est disponible dans cet onglet.', { exact: true }).waitFor()
  await translation.getByRole('button', { name: 'Récupérer cette saisie', exact: true }).click()
  assert.equal(await articleInput.innerText(), 'Copie après coupure réseau')
  for (let i = 0; i < 60 && article.translations[0].body !== 'Copie après coupure réseau'; i++) await delay(150)
  assert.equal(article.translations[0].body, 'Copie après coupure réseau')
  await publishingPage.waitForFunction(() => ![...document.querySelectorAll('button')].find(button => button.textContent.includes('Soumettre l’article'))?.disabled)
  await articleInput.press('Control+End')
  await articleInput.evaluate(element => {
    const data = new DataTransfer()
    data.setData('text/plain', 'Collage nettoyé')
    data.setData('text/html', '<p onclick="window.pasteInjection=1"><strong>Collage nettoyé</strong><script>window.pasteInjection=1</script><img src="https://invalid.example/x.png" onerror="window.pasteInjection=1"></p>')
    element.dispatchEvent(new ClipboardEvent('paste', { clipboardData: data, bubbles: true, cancelable: true }))
  })
  await articleInput.getByText('Collage nettoyé', { exact: false }).waitFor()
  assert.equal(await articleInput.locator('script,img').count(), 0)
  assert.equal(await publishingPage.evaluate(() => window.pasteInjection), undefined)
  await articleInput.press('Control+End')
  await bodyTools.getByRole('button', { name: 'Tableau 2 × 2', exact: true }).click()
  await articleInput.locator('th').first().click()
  await publishingPage.keyboard.type('Entête')
  await translation.getByRole('button', { name: 'Prévisualiser', exact: true }).click()
  await translation.locator('.editor-preview').getByRole('columnheader', { name: 'Entête', exact: true }).waitFor()
  await translation.getByRole('button', { name: 'Enregistrer cette version' }).click()
  await publishingPage.waitForFunction(() => ![...document.querySelectorAll('button')].find(button => button.textContent.includes('Soumettre l’article'))?.disabled)
  await submitArticle.click()
  await publishingPage.getByRole('heading', { name: 'Validation indépendante' }).waitFor()
  assert.equal(article.status, 'submitted')
  assert.deepEqual(articlePageErrors, [])
  await publishingPage.setViewportSize({ width: 1280, height: 900 })
  publicationMeExpired = true
  const publicationPath = `/redaction/publications/${proposalId}`
  await publishingPage.goto(base + publicationPath)
  await publishingPage.getByRole('heading', { name: 'Bibliothèque des Lucioles' }).waitFor()
  assert(publicationSessionRefreshed)
  assert(new URL(publishingPage.url()).pathname === publicationPath)
  await publishingPage.getByLabel('Périmètre géographique').selectOption('national')
  await publishingPage.reload()
  await publishingPage.getByRole('heading', { name: 'Bibliothèque des Lucioles' }).waitFor()
  assert(new URL(publishingPage.url()).pathname === publicationPath)
  assert.equal(await publishingPage.getByLabel('Périmètre géographique').inputValue(), 'regional')
  await publishingPage.screenshot({ path: join(tmpdir(), 'souplas-publication-session-refresh.png') })
  publicationReviewRequested = true
  await publishingPage.reload()
  await publishingPage.getByRole('heading', { name: 'Modifications demandées' }).waitFor()
  await publishingPage.getByText('Précisez que les images sont illustratives.').waitFor()
  await publishingPage.screenshot({ path: join(tmpdir(), 'souplas-publication-review-request.png') })
  publicationPublished = true
  await publishingPage.setExtraHTTPHeaders({ 'X-Souplas-Client-IP': '203.0.113.12' })
  await publishingPage.reload()
  await publishingPage.getByRole('heading', { name: 'Rouvrir pour correction' }).waitFor()
  await publishingPage.getByLabel('Motif de la réouverture').fill('Test de correction après publication')
  await publishingPage.getByRole('button', { name: 'Rouvrir l’article' }).click()
  await publishingPage.getByText('Édition / draft').waitFor()
  await publishingPage.getByRole('heading', { name: 'Associer une image' }).waitFor()
  await publishingPage.getByText('Aucune image active n’est disponible dans la bibliothèque.').waitFor()
  assert(publicationReopened)
  assert(new URL(publishingPage.url()).pathname === publicationPath)
  Object.assign(article, { status: 'draft', published_version: 4, version: 6 })
  const homepageErrors = []
  page.on('pageerror', error => homepageErrors.push(error.message))
  await page.goto(base + '/redaction/publications/une?q=' + encodeURIComponent(article.title))
  await page.getByRole('button', { name: 'Ajouter' }).click()
  await page.getByRole('button', { name: 'Revenir au mode automatique' }).waitFor()
  assert.deepEqual(homepageSelection.publication_ids, [articleId])
  await page.screenshot({ path: join(tmpdir(), 'souplas-une-desktop.png'), fullPage: true })
  await page.setViewportSize({ width: 390, height: 844 })
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
  await page.screenshot({ path: join(tmpdir(), 'souplas-une-mobile.png'), fullPage: true })
  await page.setViewportSize({ width: 1280, height: 900 })
  await page.getByRole('button', { name: 'Revenir au mode automatique' }).click()
  await page.getByText('Mode automatique : les articles récents occupent la une.').waitFor()
  assert.deepEqual(homepageSelection.publication_ids, [])
  assert.deepEqual(homepageErrors, [])
  const articlePath = `/redaction/publications/${articleId}`
  await page.goto(base + articlePath)
  await page.getByText('En ligne · Révision en cours', { exact: true }).waitFor()
  assert.equal(await page.getByRole('button', { name: 'Retirer du site et archiver' }).count(), 0)
  await page.getByLabel('Motif du retrait').fill('Sources à vérifier')
  await page.getByRole('button', { name: 'Demander le retrait' }).click()
  await page.getByText('En attente · Version visée 4', { exact: true }).waitFor()
  assert.equal(article.published_version, 4)
  await superPage.goto(base + '/redaction/publications/retraits')
  await superPage.setViewportSize({ width: 390, height: 844 })
  assert(await superPage.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
  await superPage.screenshot({ path: join(tmpdir(), 'souplas-demandes-retrait-mobile.png'), fullPage: true })
  await superPage.setViewportSize({ width: 1280, height: 900 })
  await superPage.getByRole('link', { name: article.title, exact: true }).click()
  const rejectForm = superPage.locator('form').filter({ has: superPage.getByRole('button', { name: 'Refuser la demande' }) })
  await rejectForm.getByLabel('Motif du refus').fill('La source est confirmée')
  await rejectForm.getByRole('button', { name: 'Refuser la demande' }).click()
  await superPage.getByText('Retrait refusé · Version visée 4', { exact: true }).waitFor()
  assert.equal(article.published_version, 4)
  await page.reload()
  await page.getByLabel('Motif du retrait').fill('Nouvel élément reçu')
  await page.getByRole('button', { name: 'Demander le retrait' }).click()
  await page.getByText('En attente · Version visée 4', { exact: true }).waitFor()
  await superPage.reload()
  await superPage.setViewportSize({ width: 390, height: 844 })
  assert(await superPage.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
  await superPage.screenshot({ path: join(tmpdir(), 'souplas-retrait-mobile.png'), fullPage: true })
  const acceptForm = superPage.locator('form').filter({ has: superPage.getByRole('button', { name: 'Accepter et archiver' }) })
  await acceptForm.getByLabel('Motif du retrait').fill('Retrait confirmé')
  assert.equal(await acceptForm.getByRole('checkbox').getAttribute('required'), '')
  await acceptForm.getByRole('checkbox').check()
  await acceptForm.getByRole('button', { name: 'Accepter et archiver' }).click()
  await superPage.getByText('Retrait accepté · Version visée 4', { exact: true }).waitFor()
  assert.equal(article.status, 'withdrawn')
  assert.equal(article.published_version, null)
  await page.reload()
  await page.getByText('Décision sur la version 4 · Retrait confirmé', { exact: true }).waitFor()
  await page.getByRole('link', { name: '← Publications', exact: true }).click()
  await page.getByRole('link', { name: 'Archives', exact: true }).click()
  await page.getByRole('heading', { name: 'Articles archivés' }).waitFor()
  await page.getByRole('link', { name: new RegExp(article.title) }).waitFor()
  console.log('Workspace smoke passed: roles, moderation, draft creation, reopening, homepage selection, withdrawal request, refusal, acceptance, confirmation, mobile layout and archives.')
} catch (error) {
  for (const [index, current] of (browser?.contexts().flatMap(context => context.pages()) ?? []).entries()) {
    console.error('Workspace failure page:', current.url())
    await current.screenshot({ path: join(tmpdir(), `souplas-workspace-failure-${index}.png`), timeout: 5000 }).catch(() => {})
  }
  throw error
} finally {
  await browser?.close()
  next?.kill()
  mock.closeAllConnections()
  await new Promise(resolve => mock.close(resolve))
}
