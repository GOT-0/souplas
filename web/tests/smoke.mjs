import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { existsSync, mkdirSync, readFileSync } from 'node:fs'
import { createServer } from 'node:http'
import { join } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'
import { chromium } from 'playwright'

const root = process.cwd()
const artifactDir = join(root, 'tests', '.artifacts')
mkdirSync(artifactDir, { recursive: true })

const articles = [
  'Des espaces publics plus accueillants : penser la ville au quotidien',
  'Langues, mémoire et avenir : pourquoi le créole compte',
  'Éducation : des idées qui prennent racine',
  'Climat, territoires, sociétés : des choix à faire maintenant',
  'La culture comme espace de rencontre et de lien',
  'Migration et appartenances : des parcours et des liens',
  'Vivre la ville autrement : des initiatives citoyennes',
  'Des voix nouvelles dans les quartiers',
  'Regards sur la vie culturelle locale',
  'La jeunesse raconte ses projets',
].map((title, index) => ({
  id: `00000000-0000-4000-8000-${String(index + 1).padStart(12, '0')}`,
  language: 'fr',
  slug: `publication-de-test-${index + 1}`,
  title,
  excerpt: 'Une publication de démonstration pour vérifier la lecture et la mise en page du site public.',
  published_at: `2025-01-${String(22 - index * 2).padStart(2, '0')}T12:00:00Z`,
}))

const cover = readFileSync(join(root, 'tests', 'fixtures', 'editorial-sample.png'))
let unavailable = false
const response = (res, status, body, type = 'application/json') => {
  res.writeHead(status, { 'content-type': type })
  res.end(type === 'application/json' ? JSON.stringify(body) : body)
}

const mock = createServer((req, res) => {
  const url = new URL(req.url ?? '/', 'http://localhost')
  if (url.pathname === '/api/v1/publications') {
    if (unavailable) {
      response(res, 503, { detail: 'Temporarily unavailable' })
      return
    }
    const language = url.searchParams.get('language')
    const offset = Number(url.searchParams.get('offset') ?? 0)
    const limit = Number(url.searchParams.get('limit') ?? 20)
    response(res, 200, language === 'fr' ? articles.slice(offset, offset + limit) : [])
    return
  }
  if (url.pathname === `/api/v1/publications/fr/${articles[0].slug}`) {
    response(res, 200, {
      ...articles[0],
      body: 'Repenser les espaces publics, c’est d’abord s’intéresser aux usages réels de la ville.\n\nDes aménagements simples peuvent améliorer la vie quotidienne.\n\nCe texte est une donnée fictive utilisée uniquement par le test navigateur.',
      media: [{
        media_id: '00000000-0000-4000-8000-000000000101', position: 0, is_cover: true,
        alt_text: 'Paysage côtier fictif utilisé pour un test', caption: 'Image de démonstration.',
        credit: 'Image synthétique de test', license: 'Test', width: 1536, height: 1024,
        url: '/api/v1/media/00000000-0000-4000-8000-000000000101/content',
      }],
    })
    return
  }
  if (url.pathname === '/api/v1/community/publications/00000000-0000-4000-8000-000000000001/comments') {
    response(res, 200, [{
      id: '00000000-0000-4000-8000-000000000201',
      author_display_name: 'Lecteur de test',
      body: 'Un commentaire de démonstration.',
      created_at: '2025-01-23T12:00:00Z',
    }])
    return
  }
  if (url.pathname === '/api/v1/media/00000000-0000-4000-8000-000000000101/content') {
    response(res, 200, cover, 'image/png')
    return
  }
  response(res, 404, { detail: 'Not found' })
})

async function freePort() {
  const server = createServer()
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve))
  const address = server.address()
  assert(address && typeof address !== 'string')
  const port = address.port
  await new Promise((resolve) => server.close(resolve))
  return port
}

async function waitFor(url) {
  for (let attempt = 0; attempt < 80; attempt++) {
    try {
      const result = await fetch(url, { redirect: 'manual' })
      if (result.status === 307 || result.status === 200) return
    } catch { /* server not ready */ }
    await delay(500)
  }
  throw new Error(`Site did not start: ${url}`)
}

let next
let browser
try {
  await new Promise((resolve) => mock.listen(0, '127.0.0.1', resolve))
  const mockAddress = mock.address()
  assert(mockAddress && typeof mockAddress !== 'string')
  const port = await freePort()
  const base = `http://127.0.0.1:${port}`
  next = spawn(process.execPath, [join(root, 'node_modules', 'next', 'dist', 'bin', 'next'), 'start', '-p', String(port)], {
    cwd: root,
    env: { ...process.env, SOUPLAS_API_URL: `http://127.0.0.1:${mockAddress.port}` },
    stdio: 'ignore',
    windowsHide: true,
  })
  await waitFor(base)

  const edge = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe'
  browser = await chromium.launch({ headless: true, executablePath: existsSync(edge) ? edge : undefined })
  const desktop = await browser.newPage({ viewport: { width: 1487, height: 1058 }, deviceScaleFactor: 1 })
  await desktop.goto(`${base}/fr`)
  await assert.doesNotReject(() => desktop.getByRole('heading', { name: articles[0].title }).waitFor())
  assert.equal(await desktop.getByRole('heading', { name: 'En ce moment' }).count(), 1)
  assert.equal(await desktop.getByRole('heading', { name: 'Notre sélection' }).count(), 1)
  await desktop.screenshot({ path: join(artifactDir, 'home-desktop.png'), fullPage: true })

  await desktop.getByRole('heading', { name: articles[0].title }).getByRole('link').click()
  await desktop.waitForURL(/\/articles\//)
  await desktop.getByRole('heading', { name: 'Commentaires approuvés' }).waitFor()
  assert.equal(await desktop.getByRole('heading', { name: 'Commentaires approuvés' }).count(), 1)
  await desktop.getByRole('heading', { name: 'Participer à la discussion' }).waitFor()
  assert.equal(await desktop.getByRole('link', { name: 'Se connecter' }).getAttribute('href'), `/compte/connexion?next=%2Ffr%2Farticles%2F${articles[0].slug}`)
  assert.equal(await desktop.getByRole('textbox', { name: 'Votre commentaire' }).count(), 0)
  const image = desktop.getByAltText('Paysage côtier fictif utilisé pour un test')
  await image.waitFor()
  await image.scrollIntoViewIfNeeded()
  await desktop.waitForFunction(() => {
    const element = document.querySelector('img[alt="Paysage côtier fictif utilisé pour un test"]')
    return element instanceof HTMLImageElement && element.complete && element.naturalWidth > 0
  })
  await desktop.screenshot({ path: join(artifactDir, 'article-desktop.png'), fullPage: true })

  await desktop.getByRole('link', { name: 'EN', exact: true }).click()
  await desktop.waitForURL('**/en')
  assert(new URL(desktop.url()).pathname === '/en')
  await desktop.getByRole('heading', { name: 'No articles have been published yet' }).waitFor()

  const mobile = await browser.newPage({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1 })
  await mobile.goto(`${base}/fr`)
  await mobile.getByRole('heading', { name: articles[0].title }).waitFor()
  const width = await mobile.evaluate(() => document.documentElement.scrollWidth)
  assert(width <= 390, `Mobile overflow: ${width}px`)
  await mobile.screenshot({ path: join(artifactDir, 'home-mobile.png'), fullPage: true })
  await mobile.getByRole('heading', { name: articles[0].title }).getByRole('link').click()
  await mobile.waitForURL(/\/articles\//)
  await mobile.getByRole('heading', { name: 'Commentaires approuvés' }).waitFor()
  const mobileImage = mobile.getByAltText('Paysage côtier fictif utilisé pour un test')
  await mobileImage.scrollIntoViewIfNeeded()
  await mobile.waitForFunction(() => {
    const element = document.querySelector('img[alt="Paysage côtier fictif utilisé pour un test"]')
    return element instanceof HTMLImageElement && element.complete && element.naturalWidth > 0
  })
  const articleWidth = await mobile.evaluate(() => document.documentElement.scrollWidth)
  assert(articleWidth <= 390, `Mobile article overflow: ${articleWidth}px`)
  await mobile.screenshot({ path: join(artifactDir, 'article-mobile.png'), fullPage: true })

  const missing = await desktop.goto(`${base}/fr/articles/absent`)
  assert.equal(missing?.status(), 404)
  await desktop.getByRole('heading', { name: 'Page introuvable' }).waitFor()

  unavailable = true
  await desktop.goto(`${base}/fr?page=3`)
  await desktop.getByRole('heading', { name: 'Les articles sont momentanément indisponibles' }).waitFor()
  unavailable = false

  console.log('Smoke test passed: home, article, media, comments, locale, 404, API outage, mobile layout.')
  console.log(`Screenshots: ${artifactDir}`)
} finally {
  await browser?.close()
  next?.kill()
  await new Promise((resolve) => mock.close(resolve))
}
