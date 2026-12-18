import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { createCipheriv, randomBytes } from 'node:crypto'
import { existsSync } from 'node:fs'
import { createServer } from 'node:net'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'
import { chromium } from 'playwright'

// The Python fixture supplies an isolated real API and short-lived test sessions.
const api = process.env.SOUPLAS_CONTACT_TEST_API
const adminToken = process.env.SOUPLAS_CONTACT_TEST_ADMIN
const editorToken = process.env.SOUPLAS_CONTACT_TEST_EDITOR
assert(api && adminToken && editorToken, 'Run through tests/test_contact_browser.py with SOUPLAS_TEST_CONTACT_BROWSER=1')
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
let browser
let next
try {
  next = spawn(process.execPath, [join(root, 'node_modules/next/dist/bin/next'), 'start', '-p', String(port), '-H', 'localhost'], { cwd: root, windowsHide: true, stdio: 'ignore', env: { ...process.env, SOUPLAS_API_URL: api, SOUPLAS_PUBLIC_BASE_URL: base, WEB_SESSION_KEY: key.toString('base64') } })
  let ready = false
  for (let i = 0; i < 100; i++) {
    try { if ((await fetch(base + '/fr/informations/contact')).ok) { ready = true; break } } catch { /* Wait for the test server. */ }
    await delay(200)
  }
  assert(ready, 'Contact test server did not start')
  const edge = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe'
  browser = await chromium.launch({ headless: true, executablePath: existsSync(edge) ? edge : undefined })
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } })
  const errors = []
  page.on('pageerror', error => errors.push(error.message))
  await page.goto(base + '/fr/articles/acces-eau')
  await page.getByRole('heading', { name: 'Notre engagement éditorial', exact: true }).waitFor()
  assert.equal(await page.getByRole('link', { name: 'correction@souplas.ht', exact: true }).getAttribute('href'), 'mailto:correction@souplas.ht')
  await page.getByRole('link', { name: 'Contacter la rédaction →', exact: true }).click()
  await page.waitForURL('**/fr/informations/contact?article=acces-eau')
  await page.locator('.contact-article').getByRole('link', { name: "Acces a l'eau" }).waitFor()
  assert.equal(await page.getByRole('link', { name: 'correction@souplas.ht', exact: true }).getAttribute('href'), 'mailto:correction@souplas.ht')
  assert.equal(await page.getByText('Informations à compléter', { exact: true }).count(), 0)
  await page.getByLabel('Votre nom', { exact: true }).fill('Lecteur fictif navigateur')
  await page.getByLabel('Votre adresse email', { exact: true }).fill('navigateur@example.org')
  await page.getByLabel('Objet', { exact: true }).fill('Correction fictive depuis le navigateur')
  const literal = 'Message fictif : <script>window.contactInjection=1</script> reste du texte.'
  await page.getByLabel('Votre message', { exact: true }).fill(literal)
  assert.match(await page.title(), /Contact/)
  await page.screenshot({ path: join(tmpdir(), 'souplas-contact-public-desktop.png'), fullPage: true })
  await page.setViewportSize({ width: 390, height: 844 })
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
  await page.screenshot({ path: join(tmpdir(), 'souplas-contact-public-mobile.png'), fullPage: true })
  await page.getByRole('button', { name: 'Envoyer le message →', exact: true }).click()
  await page.getByRole('heading', { name: 'Votre message a été reçu par la rédaction.', exact: true }).waitFor()
  const reference = await page.locator('.contact-result strong').innerText()
  assert.match(reference, /^[0-9a-f-]{36}$/)
  const admin = await browser.newContext({ viewport: { width: 1280, height: 900 } })
  await admin.addCookies([{ name: 'souplas_session', value: session(adminToken), url: base }])
  const inbox = await admin.newPage()
  inbox.on('pageerror', error => errors.push(error.message))
  await inbox.goto(base + '/redaction')
  await inbox.getByRole('link', { name: 'Messages à la rédaction', exact: true }).first().click()
  await inbox.getByRole('link', { name: 'Correction fictive depuis le navigateur', exact: true }).click()
  await inbox.waitForURL('**/redaction/contacts/' + reference)
  assert.equal(new URL(inbox.url()).pathname, '/redaction/contacts/' + reference)
  await inbox.getByText(literal, { exact: true }).waitFor()
  assert.equal(await inbox.evaluate(() => window.contactInjection), undefined)
  assert.equal(await inbox.getByRole('link', { name: 'navigateur@example.org', exact: true }).count(), 1)
  await inbox.getByRole('button', { name: 'Marquer comme traité', exact: true }).click()
  await inbox.getByRole('status').getByText('État du message enregistré.', { exact: true }).waitFor()
  await inbox.getByText('Traité · version 2', { exact: true }).waitFor()
  await inbox.screenshot({ path: join(tmpdir(), 'souplas-contact-private-desktop.png'), fullPage: true })
  await inbox.setViewportSize({ width: 390, height: 844 })
  assert(await inbox.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
  await inbox.screenshot({ path: join(tmpdir(), 'souplas-contact-private-mobile.png'), fullPage: true })
  await inbox.getByRole('button', { name: 'Remettre à traiter', exact: true }).click()
  await inbox.getByText('À traiter · version 3', { exact: true }).waitFor()
  const editor = await browser.newContext()
  await editor.addCookies([{ name: 'souplas_session', value: session(editorToken), url: base }])
  const forbidden = await editor.newPage()
  await forbidden.goto(base + '/redaction/contacts/' + reference)
  await forbidden.waitForURL('**/redaction')
  assert.equal(await forbidden.getByText(literal, { exact: true }).count(), 0)
  for (const [language, name, send] of [['ht', 'Non ou', 'Voye mesaj la →'], ['en', 'Your name', 'Send message →']]) {
    await page.goto(`${base}/${language}/informations/contact`)
    assert.equal(await page.getByRole('link', { name: 'correction@souplas.ht', exact: true }).getAttribute('href'), 'mailto:correction@souplas.ht')
    await page.getByLabel(name, { exact: true }).waitFor()
    await page.getByRole('button', { name: send, exact: true }).waitFor()
  }
  await page.goto(base + '/fr/informations/contact?article=article-inexistant')
  await page.getByText('La référence de l’article n’est plus disponible.', { exact: false }).waitFor()
  await page.getByLabel('Votre nom', { exact: true }).fill('Saisie conservée')
  await page.getByLabel('Votre adresse email', { exact: true }).fill('coupure@example.org')
  await page.getByLabel('Objet', { exact: true }).fill('Essai de coupure réseau')
  await page.getByLabel('Votre message', { exact: true }).fill('Le message est conservé pendant la coupure réseau.')
  await page.context().setOffline(true)
  await page.getByRole('button', { name: 'Envoyer le message →', exact: true }).click()
  await page.getByRole('alert').getByText('Le message n’a pas pu être envoyé.', { exact: false }).waitFor()
  assert.equal(await page.getByLabel('Votre nom', { exact: true }).inputValue(), 'Saisie conservée')
  assert.equal(await page.getByLabel('Votre message', { exact: true }).inputValue(), 'Le message est conservé pendant la coupure réseau.')
  await page.context().setOffline(false)
  assert.deepEqual(errors, [])
  console.log('Contact real-API browser test passed: article reference, private receipt, processing history, RBAC, three languages, mobile and network recovery.')
} catch (error) {
  for (const [index, current] of (browser?.contexts().flatMap(context => context.pages()) ?? []).entries()) {
    console.error('Contact failure URL:', current.url())
    await current.screenshot({ path: join(tmpdir(), `souplas-contact-failure-${index}.png`), timeout: 5000 }).catch(() => {})
  }
  throw error
} finally {
  await browser?.close()
  next?.kill('SIGKILL')
}
