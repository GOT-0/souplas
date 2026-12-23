import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { createCipheriv, randomBytes } from 'node:crypto'
import { existsSync } from 'node:fs'
import { createServer } from 'node:net'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'
import { chromium } from 'playwright'

const api = process.env.SOUPLAS_RELEASE_TEST_API
const superToken = process.env.SOUPLAS_RELEASE_TEST_SUPER
const adminToken = process.env.SOUPLAS_RELEASE_TEST_ADMIN
const id = process.env.SOUPLAS_RELEASE_TEST_ID
const directId = process.env.SOUPLAS_RELEASE_TEST_DIRECT
assert(api && superToken && adminToken && id && directId, 'Run tests/test_release_browser.py with SOUPLAS_TEST_RELEASE_BROWSER=1')
const root = process.cwd()
const key = randomBytes(32)
const probe = createServer()
await new Promise(resolve => probe.listen(0, '127.0.0.1', resolve))
const port = probe.address().port
await new Promise(resolve => probe.close(resolve))
const base = `http://localhost:${port}`
function session(accessToken) {
  const iv = randomBytes(12)
  const cipher = createCipheriv('aes-256-gcm', key, iv)
  const bytes = Buffer.concat([cipher.update(JSON.stringify({ access_token: accessToken, refresh_token: 'unused-test-refresh', expires_in: 900 })), cipher.final()])
  return Buffer.concat([iv, cipher.getAuthTag(), bytes]).toString('base64url')
}
async function read(path) {
  const response = await fetch(`${api}/api/v1${path}`, { headers: { Authorization: `Bearer ${superToken}` } })
  assert.equal(response.status, 200)
  return response.json()
}
let browser
let next
try {
  next = spawn(process.execPath, [join(root, 'node_modules/next/dist/bin/next'), 'start', '-p', String(port), '-H', 'localhost'], { cwd: root, windowsHide: true, stdio: 'ignore', env: { ...process.env, SOUPLAS_API_URL: api, SOUPLAS_PUBLIC_API_URL: api, SOUPLAS_PUBLIC_BASE_URL: base, WEB_SESSION_KEY: key.toString('base64') } })
  let ready = false
  for (let i = 0; i < 100; i++) {
    try { if ((await fetch(base + '/compte/connexion')).ok) { ready = true; break } } catch { /* Test server startup. */ }
    await delay(200)
  }
  assert(ready)
  const edge = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe'
  browser = await chromium.launch({ headless: true, executablePath: existsSync(edge) ? edge : undefined })
  const context = await browser.newContext({ viewport: { width: 1280, height: 900 } })
  await context.addCookies([{ name: 'souplas_session', value: session(superToken), url: base }])
  const page = await context.newPage()
  const errors = []
  page.on('pageerror', error => errors.push(error.message))
  const path = `/redaction/publications/${id}`
  const plan = await read(`/editorial/publications/${id}/release-plan`)
  const versions = Object.fromEntries(plan.languages.map(item => [item.language, item.approved_version]))
  await page.goto(base + path)
  await page.getByRole('heading', { name: 'Mise en ligne', exact: true }).waitFor()
  const panel = page.locator('#release-panel')
  const confirm = panel.getByLabel('Je confirme la mise en ligne des langues sélectionnées et de leurs versions approuvées.', { exact: true })
  const publish = panel.getByRole('button', { name: 'Publier la sélection →', exact: true })
  assert(await panel.getByLabel('Sélectionner FR', { exact: true }).isChecked())
  assert(await panel.getByLabel('Sélectionner FR', { exact: true }).isDisabled())
  assert(await publish.isDisabled())
  await panel.getByLabel('Sélectionner EN', { exact: true }).check()
  await confirm.check()
  assert(await publish.isEnabled())
  await panel.getByLabel('Sélectionner EN', { exact: true }).uncheck()
  assert(!(await confirm.isChecked()) && await publish.isDisabled())
  await panel.getByLabel('Sélectionner EN', { exact: true }).check()
  assert(!(await panel.getByLabel('Sélectionner HT', { exact: true }).isChecked()))
  await confirm.check()
  await panel.screenshot({ path: join(tmpdir(), 'souplas-release-desktop.png') })
  for (const width of [320, 390, 768]) {
    await page.setViewportSize({ width, height: 900 })
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `Release overflow at ${width}`)
  }
  await panel.screenshot({ path: join(tmpdir(), 'souplas-release-tablet.png') })
  await page.setViewportSize({ width: 390, height: 844 })
  await panel.screenshot({ path: join(tmpdir(), 'souplas-release-mobile.png') })
  await publish.click()
  await page.waitForURL('**?succes=1')
  await panel.getByRole('heading', { name: 'Versions déjà en ligne', exact: true }).waitFor()
  const released = await read(`/editorial/publications/${id}`)
  const workflow = Object.fromEntries(released.translation_workflows.map(item => [item.language, item]))
  assert.equal(workflow.fr.published_version, versions.fr)
  assert.equal(workflow.en.published_version, versions.en)
  assert.equal(workflow.ht.published_version, null)
  assert.equal((await fetch(`${api}/api/v1/publications/ht/article-ht`)).status, 404)
  assert.equal((await fetch(`${api}/api/v1/publications/fr/acces-eau`)).status, 200)
  assert.equal((await fetch(`${api}/api/v1/publications/en/article-en`)).status, 200)
  const events = (await read(`/editorial/publications/${id}/events?limit=100`)).filter(item => item.action.endsWith('.published'))
  assert.equal(events.length, 2)
  assert.equal(events[0].details.release_batch_id, events[1].details.release_batch_id)
  assert.deepEqual(events[0].details.selected_versions, { en: versions.en, fr: versions.fr })
  await panel.getByLabel('Sélectionner HT', { exact: true }).check()
  await confirm.check()
  await publish.click()
  await panel.waitFor({ state: 'detached' })
  const final = await read(`/editorial/publications/${id}`)
  const after = Object.fromEntries(final.translation_workflows.map(item => [item.language, item]))
  assert.equal(after.fr.published_version, versions.fr)
  assert.equal(after.en.published_version, versions.en)
  assert.equal(after.ht.published_version, versions.ht)
  assert.equal(after.fr.first_published_at, workflow.fr.first_published_at)
  const admin = await browser.newContext()
  await admin.addCookies([{ name: 'souplas_session', value: session(adminToken), url: base }])
  const adminPage = await admin.newPage()
  await adminPage.goto(base + path)
  assert.equal(await adminPage.locator('#release-panel').count(), 0)
  await page.goto(base + `/redaction/publications/${directId}`)
  await page.getByRole('heading', { name: 'Publication directe exceptionnelle', exact: true }).waitFor()
  await page.getByLabel('Motif de l’exception', { exact: true }).fill('Test fictif du récapitulatif de l’exception')
  await page.getByLabel('Je confirme la validation et la mise en ligne de mon article.', { exact: true }).check()
  await page.getByRole('button', { name: 'Publier directement', exact: true }).click()
  await page.getByText('Édition / published', { exact: true }).waitFor()
  const directEvents = await read(`/editorial/publications/${directId}/events?limit=100`)
  assert(directEvents.some(event => event.action === 'publication.approved' && event.details.super_admin_override))
  assert(directEvents.some(event => event.action === 'publication.published' && event.details.direct_exception))
  assert.deepEqual(errors, [])
  console.log('Release real-API browser test passed: exact approved versions, confirmation reset, FR+EN selection, later HT, preserved dates, Admin restriction, direct exception, desktop/tablet/mobile.')
} catch (error) {
  for (const [index, current] of (browser?.contexts().flatMap(context => context.pages()) ?? []).entries()) {
    console.error('Release failure URL:', current.url())
    await current.screenshot({ path: join(tmpdir(), `souplas-release-failure-${index}.png`), timeout: 5000 }).catch(() => {})
  }
  throw error
} finally {
  await browser?.close()
  next?.kill('SIGKILL')
}
