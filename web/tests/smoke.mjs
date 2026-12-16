import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { existsSync, mkdirSync, readFileSync } from 'node:fs'
import { createServer } from 'node:http'
import { createCipheriv, randomBytes } from 'node:crypto'
import { join } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'
import { chromium } from 'playwright'

const root = process.cwd()
const testSessionKey = Buffer.alloc(32, 7)
function testSession(accessToken) {
  const iv = randomBytes(12)
  const cipher = createCipheriv('aes-256-gcm', testSessionKey, iv)
  const ciphertext = Buffer.concat([cipher.update(JSON.stringify({ access_token: accessToken, refresh_token: 'test-refresh', expires_in: 3600 })), cipher.final()])
  return Buffer.concat([iv, cipher.getAuthTag(), ciphertext]).toString('base64url')
}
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
  'Un quartier imagine sa nouvelle bibliothèque',
  'La politique publique sous le regard des citoyens',
].map((title, index) => ({
  id: `00000000-0000-4000-8000-${String(index + 1).padStart(12, '0')}`,
  language: 'fr',
  slug: `publication-de-test-${index + 1}`,
  title,
  excerpt: 'Une publication de démonstration pour vérifier la lecture et la mise en page du site public.',
  published_at: `2025-01-${String(22 - index).padStart(2, '0')}T12:00:00Z`,
  geographic_scope: index === 11 ? 'national' : 'regional',
  category: index === 11 ? 'politique' : 'vie-locale',
  topics: index === 11 ? ['faits-marquants'] : index === 0 ? ['sante'] : [],
}))

const cover = readFileSync(join(root, 'tests', 'fixtures', 'editorial-sample.png'))
let unavailable = false
let homepageUnavailable = false
let empty = false
let homepageChoice = null
let richView = false
const response = (res, status, body, type = 'application/json') => {
  res.writeHead(status, { 'content-type': type })
  res.end(type === 'application/json' ? JSON.stringify(body) : body)
}

const mock = createServer((req, res) => {
  const url = new URL(req.url ?? '/', 'http://localhost')
  if (url.pathname === '/api/v1/auth/me') {
    const editorial = req.headers.authorization === 'Bearer test-editor'
    response(res, 200, { id: '00000000-0000-4000-8000-000000000301', email: 'lecteur@example.test', display_name: 'Camille Test', status: 'active', email_verified: true, permissions: editorial ? ['publications.read'] : ['comments.read_own'] })
    return
  }
  if (url.pathname === '/api/v1/newsletter/account') {
    response(res, 200, { status: null, language: null })
    return
  }
  if (url.pathname === '/api/v1/publications/geography/countries') {
    response(res, 200, [{ code: 'HT', alpha3: 'HTI', name: 'Haiti', continent: 'America' }, { code: 'FR', alpha3: 'FRA', name: 'France', continent: 'Europe' }])
    return
  }
  if (url.pathname === '/api/v1/publications/geography/departments') {
    response(res, 200, [{ code: 'HT-OU', name: 'Ouest' }])
    return
  }
  if (url.pathname === '/api/v1/publications/homepage') {
    if (unavailable || homepageUnavailable) { response(res, 503, { detail: 'Temporarily unavailable' }); return }
    response(res, 200, url.searchParams.get('language') === 'fr' && !empty
      ? (homepageChoice ?? articles.slice(0, 3)).map(article => ({ ...article, cover_media: null })) : [])
    return
  }
  if (url.pathname === '/api/v1/publications') {
    if (unavailable) {
      response(res, 503, { detail: 'Temporarily unavailable' })
      return
    }
    const language = url.searchParams.get('language')
    const offset = Number(url.searchParams.get('offset') ?? 0)
    const limit = Number(url.searchParams.get('limit') ?? 20)
    const filtered = articles.filter(article => {
      if (url.searchParams.has('geographic_scope') && article.geographic_scope !== url.searchParams.get('geographic_scope')) return false
      if (url.searchParams.has('category') && article.category !== url.searchParams.get('category')) return false
      if (url.searchParams.has('topic') && !article.topics.includes(url.searchParams.get('topic'))) return false
      if (url.searchParams.get('major_issues') === 'true' && !article.topics.some(topic => ['environnement', 'sante', 'education', 'initiatives-citoyennes'].includes(topic))) return false
      return true
    })
    response(res, 200, language === 'fr' && !empty ? filtered.slice(offset, offset + limit) : [])
    return
  }
  if (url.pathname === '/api/v1/publications/search') {
    const language = url.searchParams.get('language')
    const offset = Number(url.searchParams.get('offset') ?? 0)
    const limit = Number(url.searchParams.get('limit') ?? 12)
    const query = (url.searchParams.get('q') ?? '').toLocaleLowerCase('fr')
    const rubric = url.searchParams.get('rubric')
    const scope = url.searchParams.get('geographic_scope')
    const filtered = language === 'fr' && !empty ? articles.filter(article =>
      (!query || article.title.toLocaleLowerCase('fr').includes(query)) &&
      (!rubric || article.category === rubric) &&
      (!scope || article.geographic_scope === scope)
    ) : []
    response(res, 200, {
      items: filtered.slice(offset, offset + limit).map(article => ({ ...article, author_display_name: 'Auteur de test', cover_media: null })),
      total: filtered.length, limit, offset,
    })
    return
  }
  if (url.pathname === `/api/v1/publications/fr/${articles[0].slug}`) {
    response(res, 200, {
      ...articles[0],
      author_display_name: 'Auteur de test',
      public_updated_at: '2025-01-23T03:30:00Z',
      locality: 'Quartier fictif',
      body: 'Repenser les espaces publics, c’est d’abord s’intéresser aux usages réels de la ville.\n\nDes aménagements simples peuvent améliorer la vie quotidienne.\n\nCe texte est une donnée fictive utilisée uniquement par le test navigateur.\n\nTexte littéral : <em>ne pas interpréter</em> & <script>aucun code</script>.',
      ...(richView ? {
        body_document: { type: 'doc', content: [
          { type: 'heading', attrs: { level: 2 }, content: [{ type: 'text', text: 'Intertitre enrichi' }] },
          { type: 'paragraph', content: [{ type: 'text', text: 'Texte avant image', marks: [{ type: 'bold' }, { type: 'underline' }] }] },
          { type: 'image', attrs: { media_id: '00000000-0000-4000-8000-000000000102', alt: 'Image intégrée au texte', caption: 'Légende intégrée' } },
          { type: 'paragraph', content: [{ type: 'text', text: 'Texte après image' }] },
          { type: 'table', content: [{ type: 'tableRow', content: [{ type: 'tableHeader', content: [{ type: 'paragraph', content: [{ type: 'text', text: 'En-tête' }] }] }, { type: 'tableCell', content: [{ type: 'paragraph', content: [{ type: 'text', text: 'Valeur' }] }] }] }] },
        ] },
        public_references: 'Référence publique',
        references_document: { type: 'doc', content: [{ type: 'paragraph', content: [{ type: 'text', text: 'Référence publique', marks: [{ type: 'link', attrs: { href: 'https://example.org/reference' } }] }] }] },
      } : {}),
      media: [{
        media_id: '00000000-0000-4000-8000-000000000101', position: 0, is_cover: true,
        alt_text: 'Paysage côtier fictif utilisé pour un test', caption: 'Image de démonstration.',
        credit: 'Image synthétique de test', license: 'Test', width: 1536, height: 1024,
        url: '/api/v1/media/00000000-0000-4000-8000-000000000101/content',
      }, ...(richView ? [{ media_id: '00000000-0000-4000-8000-000000000102', position: 1, is_cover: false, alt_text: 'Image intégrée au texte', caption: 'Légende intégrée', credit: 'Crédit de la médiathèque', license: 'Test', width: 1536, height: 1024, url: '/api/v1/media/00000000-0000-4000-8000-000000000102/content' }] : [])],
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
  if (/^\/api\/v1\/media\/00000000-0000-4000-8000-00000000010[12]\/content$/.test(url.pathname)) {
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
    env: { ...process.env, SOUPLAS_API_URL: `http://127.0.0.1:${mockAddress.port}`, WEB_SESSION_KEY: testSessionKey.toString('base64') },
    stdio: 'ignore',
    windowsHide: true,
  })
  await waitFor(base)

  const edge = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe'
  browser = await chromium.launch({ headless: true, executablePath: existsSync(edge) ? edge : undefined })
  const desktop = await browser.newPage({ viewport: { width: 1487, height: 1058 }, deviceScaleFactor: 1 })
  const editorialContext = await browser.newContext({ viewport: { width: 1280, height: 900 } })
  await editorialContext.addCookies([{ name: 'souplas_session', value: testSession('test-editor'), url: base }])
  const editorialPage = await editorialContext.newPage()
  await editorialPage.goto(`${base}/fr`)
  await editorialPage.locator('.site-nav__profile summary').click()
  const studioLink = editorialPage.getByRole('link', { name: /Espace rédaction/ })
  assert.equal(await studioLink.getAttribute('href'), '/redaction')
  await studioLink.click()
  await editorialPage.waitForURL('**/redaction')
  await editorialPage.getByRole('heading', { name: 'Bonjour, Camille Test.' }).waitFor()
  await editorialPage.goto(`${base}/compte/profil`)
  await editorialPage.getByRole('heading', { name: 'Mon profil' }).waitFor()
  assert.equal(await editorialPage.getByText('Camille Test').count() > 0, true)
  await editorialPage.screenshot({ path: join(artifactDir, 'profile-desktop.png'), fullPage: true })
  await editorialPage.getByRole('link', { name: /Paramètres du compte/ }).click()
  await editorialPage.getByRole('heading', { name: 'Paramètres du compte' }).waitFor()
  await editorialPage.screenshot({ path: join(artifactDir, 'settings-desktop.png'), fullPage: true })
  await editorialPage.setViewportSize({ width: 390, height: 844 })
  await editorialPage.reload()
  assert((await editorialPage.evaluate(() => document.documentElement.scrollWidth)) <= 390)
  await editorialPage.screenshot({ path: join(artifactDir, 'settings-mobile.png'), fullPage: true })
  await editorialPage.setViewportSize({ width: 320, height: 844 })
  await editorialPage.goto(`${base}/compte/profil`)
  assert((await editorialPage.evaluate(() => document.documentElement.scrollWidth)) <= 320, 'Profile overflow at 320px')
  await editorialPage.screenshot({ path: join(artifactDir, 'profile-320.png'), fullPage: true })
  await editorialContext.close()
  const readerContext = await browser.newContext()
  await readerContext.addCookies([{ name: 'souplas_session', value: testSession('test-reader'), url: base }])
  const readerPage = await readerContext.newPage()
  await readerPage.goto(`${base}/fr`)
  await readerPage.locator('.site-nav__profile summary').click()
  assert.equal(await readerPage.locator('.site-nav__studio-link').count(), 0)
  await readerContext.close()
  await desktop.goto(`${base}/fr`)
  await assert.doesNotReject(() => desktop.getByRole('heading', { name: articles[0].title }).waitFor())
  await desktop.getByRole('contentinfo').getByRole('link', { name: 'À propos' }).click()
  await desktop.waitForURL('**/fr/informations/a-propos')
  await desktop.getByRole('heading', { name: 'Notre mission' }).waitFor()
  await desktop.screenshot({ path: join(artifactDir, 'institutional-about-desktop.png'), fullPage: true })
  await desktop.getByRole('link', { name: /Contacter la rédaction/ }).click()
  await desktop.waitForURL('**/fr/informations/contact')
  await desktop.getByRole('heading', { name: 'Écrire à la rédaction', exact: true }).waitFor()
  await desktop.getByLabel('Votre message', { exact: true }).waitFor()
  await desktop.getByRole('navigation', { name: 'Pages institutionnelles' }).getByRole('link', { name: /Mentions légales/ }).click()
  await desktop.waitForURL('**/fr/informations/mentions-legales')
  await desktop.getByText('Olcème EXILUS').waitFor()
  await desktop.getByRole('link', { name: /Politique de confidentialité/ }).last().click()
  await desktop.waitForURL('**/fr/informations/confidentialite')
  await desktop.getByRole('heading', { name: 'Protection des sources' }).waitFor()
  assert.equal((await desktop.goto(`${base}/fr/informations/inconnue`))?.status(), 404)
  await desktop.goto(`${base}/en/informations/a-propos`)
  await desktop.getByRole('heading', { name: 'About us' }).waitFor()
  await desktop.getByText('This document is currently available in French.').waitFor()
  await desktop.goto(`${base}/fr`)
  assert.equal(await desktop.getByRole('heading', { name: 'Dernières actualités' }).count(), 1)
  assert.equal(await desktop.getByRole('heading', { name: 'Notre sélection' }).count(), 1)
  await desktop.screenshot({ path: join(artifactDir, 'home-desktop.png'), fullPage: true })
  homepageUnavailable = true
  await desktop.goto(`${base}/fr`)
  await desktop.getByRole('heading', { name: articles[0].title }).waitFor()
  assert.equal(await desktop.getByText('Les articles sont momentanément indisponibles').count(), 0)
  homepageUnavailable = false
  homepageChoice = [articles[10], articles[1]]
  await desktop.goto(`${base}/fr`)
  await desktop.getByRole('heading', { name: articles[10].title }).waitFor()
  assert.equal(await desktop.locator('.hero-teaser').count(), 1)
  await desktop.goto(`${base}/fr?page=2`)
  await desktop.getByRole('heading', { name: articles[10].title }).waitFor()
  homepageChoice = null
  await desktop.goto(`${base}/fr`)
  await desktop.goto(`${base}/fr/articles`)
  await desktop.getByRole('heading', { name: 'Articles', exact: true }).waitFor()
  assert.equal(await desktop.locator('.publication-card').count(), 12)
  // Contextual geography, dependent countries and canonical legacy URLs.
  assert.equal(await desktop.locator('select[name="department_code"]').count(), 0)
  assert.equal(await desktop.locator('select[name="country_code"]').count(), 0)
  await desktop.locator('select[name="geographic_scope"]').selectOption('regional')
  await desktop.locator('select[name="department_code"]').waitFor()
  assert.equal(await desktop.locator('select[name="continent"]').count(), 0)
  await desktop.locator('select[name="geographic_scope"]').selectOption('international')
  assert.equal(await desktop.locator('select[name="department_code"]').count(), 0)
  await desktop.locator('select[name="country_code"]').selectOption('FR')
  await desktop.locator('select[name="continent"]').selectOption('America')
  assert.equal(await desktop.locator('select[name="country_code"]').inputValue(), '')
  assert.equal(await desktop.locator('select[name="country_code"] option[value="FR"]').count(), 0)
  assert.equal(await desktop.locator('select[name="country_code"] option[value="HT"]').count(), 0)
  await desktop.goto(`${base}/fr/actualites/national?geographic_scope=international&department_code=HT-OU&country_code=FR&q=ville`)
  await desktop.waitForURL(`${base}/fr/actualites/national?q=ville`)
  assert.equal(await desktop.locator('select[name="geographic_scope"]').count(), 0)
  assert.equal(await desktop.locator('select[name="country_code"]').count(), 0)
  await desktop.getByRole('link', { name: 'Réinitialiser les filtres' }).click()
  await desktop.waitForURL(`${base}/fr/actualites/national`)
  await desktop.goto(`${base}/fr/rubriques/economie?published_from=2026-02-30&published_to=2026-12-01`)
  await desktop.waitForURL(`${base}/fr/rubriques/economie?published_to=2026-12-01`)
  assert.equal(await desktop.locator('input[name="published_to"]').inputValue(), '2026-12-01')
  await desktop.goto(`${base}/fr/articles?published_from=2026-12-20&published_to=2026-12-01`)
  await desktop.waitForURL(`${base}/fr/articles`)
  await desktop.goto(`${base}/fr/rubriques/sante`)
  await desktop.getByRole('heading', { name: 'Santé', exact: true }).waitFor()
  assert.equal(await desktop.locator('.publication-card').count(), 0)
  await desktop.goto(`${base}/fr/actualites/national`)
  await desktop.getByRole('heading', { name: 'Actualité nationale' }).waitFor()
  assert.equal(await desktop.locator('.publication-card').count(), 1)
  await desktop.goto(`${base}/fr/actualites/regional`)
  await desktop.getByRole('heading', { name: 'Actualité régionale' }).waitFor()
  assert.equal(await desktop.locator('.publication-card').count(), 11)
  await desktop.goto(`${base}/fr/articles?q=biblioth%C3%A8que`)
  await desktop.getByText(articles[10].title).waitFor()
  assert.equal(await desktop.locator('.publication-card').count(), 1)
  await desktop.goto(`${base}/fr/themes/regions`)
  await desktop.getByRole('heading', { name: 'Régions', exact: true }).waitFor()
  await desktop.locator('.theme-story').first().waitFor()
  assert.equal(await desktop.locator('.theme-story').count(), 10)
  await desktop.screenshot({ path: join(artifactDir, 'theme-desktop.png'), fullPage: true })
  await desktop.getByRole('link', { name: /Vie locale/ }).first().click()
  await desktop.waitForURL('**/fr/themes/regions/vie-locale')
  await desktop.locator('.theme-story').first().waitFor()
  assert.equal(await desktop.locator('.theme-story').count(), 10)
  await desktop.getByRole('navigation', { name: 'Pagination' }).getByRole('link', { name: /Articles plus anciens/ }).click()
  await desktop.waitForURL('**/fr/themes/regions/vie-locale?page=2')
  await desktop.waitForFunction(() => document.querySelectorAll('.theme-story').length === 1)
  assert.equal(await desktop.locator('.theme-story').count(), 1)
  await desktop.goto(`${base}/fr/themes/grands-enjeux/sante`)
  assert.equal(await desktop.locator('.theme-story').count(), 1)
  assert.equal(await desktop.locator('.theme-story a[href="/fr/articles/publication-de-test-1"]').count(), 2)
  await desktop.goto(`${base}/fr/themes/haiti/faits-marquants`)
  assert.equal(await desktop.locator('.theme-story').count(), 1)
  await desktop.goto(`${base}/en/themes/haiti`)
  await desktop.getByRole('heading', { name: 'Haiti', exact: true }).waitFor()
  await desktop.getByText('No articles in this section yet.').waitFor()
  await desktop.goto(`${base}/ht/themes/regions`)
  await desktop.getByRole('heading', { name: 'Rejyon', exact: true }).waitFor()
  await desktop.goto(`${base}/fr`)

  await desktop.getByRole('heading', { name: articles[0].title }).getByRole('link').click()
  await desktop.waitForURL(/\/articles\//)
  await desktop.getByText('Par Auteur de test', { exact: true }).waitFor()
  await desktop.getByText('Quartier fictif', { exact: true }).waitFor()
  const updatedTime = desktop.locator('time[datetime="2025-01-23T03:30:00Z"]')
  assert.match(await updatedTime.innerText(), /22 janvier 2025/)
  assert.match(await updatedTime.innerText(), /22:30/)
  await desktop.getByRole('heading', { name: 'Commentaires approuvés' }).waitFor()
  assert.equal(await desktop.getByRole('heading', { name: 'Commentaires approuvés' }).count(), 1)
  await desktop.getByRole('heading', { name: 'Participer à la discussion' }).waitFor()
  assert.equal(await desktop.getByRole('textbox', { name: 'Votre commentaire' }).count(), 1)
  assert.equal(await desktop.getByRole('textbox', { name: 'Pseudonyme' }).count(), 1)
  const image = desktop.getByAltText('Paysage côtier fictif utilisé pour un test')
  await image.waitFor()
  await image.scrollIntoViewIfNeeded()
  await desktop.waitForFunction(() => {
    const element = document.querySelector('img[alt="Paysage côtier fictif utilisé pour un test"]')
    return element instanceof HTMLImageElement && element.complete && element.naturalWidth > 0
  })
  await desktop.screenshot({ path: join(artifactDir, 'article-desktop.png'), fullPage: true })
  await desktop.getByText('Texte littéral : <em>ne pas interpréter</em> & <script>aucun code</script>.', { exact: true }).waitFor()
  assert.equal(await desktop.locator('.article-body script, .article-body em').count(), 0)
  richView = true
  await desktop.reload()
  await desktop.getByRole('heading', { name: 'Intertitre enrichi' }).waitFor()
  await desktop.locator('.article-body strong').getByText('Texte avant image', { exact: true }).waitFor()
  await desktop.locator('.article-body u').getByText('Texte avant image', { exact: true }).waitFor()
  await desktop.getByAltText('Image intégrée au texte').waitFor()
  await desktop.getByRole('columnheader', { name: 'En-tête' }).waitFor()
  const reference = desktop.getByRole('link', { name: 'Référence publique', exact: true })
  assert.equal(await reference.getAttribute('href'), 'https://example.org/reference')
  assert.match(await reference.getAttribute('rel'), /noopener/)
  const order = await desktop.locator('.article-body .rich-text > *').evaluateAll(nodes => nodes.map(node => node.tagName))
  assert.deepEqual(order, ['H2', 'P', 'FIGURE', 'P', 'DIV'])
  await desktop.setViewportSize({ width: 390, height: 844 })
  assert((await desktop.evaluate(() => document.documentElement.scrollWidth)) <= 390)
  await desktop.screenshot({ path: join(artifactDir, 'article-rich-mobile.png'), fullPage: true })
  await desktop.setViewportSize({ width: 1440, height: 1000 })
  richView = false

  await desktop.locator('.site-nav__language-menu summary').click()
  await desktop.locator('.site-nav__language-menu').getByRole('link', { name: 'English' }).click()
  await desktop.waitForURL('**/en/articles')
  assert(new URL(desktop.url()).pathname === '/en/articles')
  await desktop.getByText('No articles have been published yet', { exact: true }).waitFor()

  const mobile = await browser.newPage({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1 })
  await mobile.goto(`${base}/ht/articles`)
  await mobile.getByText('Filtè rechèch', { exact: true }).click()
  assert.equal(await mobile.locator('form.publication-filters').isVisible(), false)
  await mobile.getByText('Filtè rechèch', { exact: true }).click()
  assert.equal(await mobile.locator('form.publication-filters').isVisible(), true)
  await mobile.locator('select[name="geographic_scope"]').selectOption('international')
  await mobile.locator('select[name="continent"]').selectOption('Europe')
  assert.equal(await mobile.locator('select[name="country_code"] option[value="FR"]').count(), 1)
  assert((await mobile.evaluate(() => document.documentElement.scrollWidth)) <= 390)
  await mobile.goto(`${base}/fr`)
  await mobile.getByRole('heading', { name: articles[0].title }).waitFor()
  await mobile.goto(`${base}/fr/informations/confidentialite`)
  await mobile.getByRole('heading', { name: 'Politique de confidentialité' }).waitFor()
  assert((await mobile.evaluate(() => document.documentElement.scrollWidth)) <= 390)
  await mobile.screenshot({ path: join(artifactDir, 'institutional-privacy-mobile.png'), fullPage: true })
  await mobile.goto(`${base}/fr`)
  const width = await mobile.evaluate(() => document.documentElement.scrollWidth)
  assert(width <= 390, `Mobile overflow: ${width}px`)
  await mobile.goto(`${base}/fr/actualites/regional`)
  await mobile.getByRole('heading', { name: 'Actualité régionale' }).waitFor()
  assert((await mobile.evaluate(() => document.documentElement.scrollWidth)) <= 390)
  const mobileMenu = mobile.locator('.site-menu-toggle')
  await mobileMenu.click()
  assert.equal(await mobileMenu.getAttribute('aria-expanded'), 'true')
  await mobile.locator('.site-nav__news summary').click()
  await mobile.locator('.site-nav__news-menu').getByRole('link', { name: 'Actualité nationale' }).click()
  await mobile.waitForURL('**/fr/actualites/national')
  await mobile.getByRole('heading', { name: 'Actualité nationale' }).waitFor()
  assert.equal(await mobile.locator('.site-nav__news').evaluate(element => element.open), false)
  assert.equal(await mobileMenu.getAttribute('aria-expanded'), 'false')
  await mobileMenu.click()
  await mobile.keyboard.press('Escape')
  assert.equal(await mobileMenu.getAttribute('aria-expanded'), 'false')
  await mobile.screenshot({ path: join(artifactDir, 'scope-mobile.png'), fullPage: true })
  await mobile.goto(`${base}/fr/articles`)
  assert((await mobile.evaluate(() => document.documentElement.scrollWidth)) <= 390)
  await mobile.screenshot({ path: join(artifactDir, 'articles-mobile.png'), fullPage: true })
  await mobile.goto(`${base}/fr/themes/grands-enjeux`)
  assert((await mobile.evaluate(() => document.documentElement.scrollWidth)) <= 390)
  await mobile.screenshot({ path: join(artifactDir, 'theme-mobile.png'), fullPage: true })
  await mobile.goto(`${base}/fr`)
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

  empty = true
  await desktop.goto(`${base}/fr?preview=1`)
  await desktop.getByRole('heading', { name: 'Aucun article publié pour le moment' }).waitFor()
  assert.equal(await desktop.locator('.magazine-hero').count(), 0)
  assert.equal(await desktop.locator('a[href*="/demo/"]').count(), 0)
  await desktop.goto(`${base}/fr/articles`)
  await desktop.getByText('Aucun article publié pour le moment', { exact: true }).waitFor()
  empty = false

  unavailable = true
  await desktop.goto(`${base}/fr?page=3`)
  await desktop.getByRole('heading', { name: 'Les articles sont momentanément indisponibles' }).waitFor()
  await desktop.goto(`${base}/fr/themes/regions`)
  await desktop.getByRole('alert').getByText('Réessayez dans quelques instants.').waitFor()
  unavailable = false

  const responsiveWidths = [320, 360, 375, 390, 414, 768, 1024, 1280, 1440, 1920]
  const responsivePaths = ['/fr', '/fr/articles', '/fr/articles?q=biblioth%C3%A8que', '/fr/articles/publication-de-test-1', '/fr/informations/a-propos', '/fr/actualites/regional', '/fr/rubriques/sante', '/fr/themes/regions', '/compte/connexion', '/compte/inscription', '/compte/mot-de-passe']
  for (const width of responsiveWidths) {
    await mobile.setViewportSize({ width, height: width < 700 ? 844 : 900 })
    for (const path of responsivePaths) {
      await mobile.goto(`${base}${path}`)
      await mobile.locator('main:not(.theme-page__loading)').waitFor()
      const scrollWidth = await mobile.evaluate(() => document.documentElement.scrollWidth)
      assert(scrollWidth <= width, `Horizontal overflow at ${width}px on ${path}: ${scrollWidth}px`)
    }
    if (width === 320 || width === 768 || width === 1440) {
      await mobile.goto(`${base}/fr`)
      await mobile.screenshot({ path: join(artifactDir, `home-${width}.png`), fullPage: true })
      if (width <= 768) {
        const toggle = mobile.locator('.site-menu-toggle')
        const box = await toggle.boundingBox()
        assert(box && box.width >= 44 && box.height >= 44, `Menu touch target too small at ${width}px`)
        await toggle.click()
        await mobile.locator('.site-nav__rubrics summary').click()
        assert((await mobile.evaluate(() => document.documentElement.scrollWidth)) <= width, `Open menu overflow at ${width}px`)
        await mobile.screenshot({ path: join(artifactDir, `menu-${width}.png`), fullPage: false })
        await mobile.keyboard.press('Escape')
      }
    }
  }
  await mobile.setViewportSize({ width: 844, height: 390 })
  await mobile.goto(`${base}/fr`)
  assert((await mobile.evaluate(() => document.documentElement.scrollWidth)) <= 844, 'Landscape overflow')

  console.log('Smoke test passed: editorial access, profile, settings, home, article, media, comments, locale, 404, API outage, responsive widths 320–1920 and landscape.')
  console.log(`Screenshots: ${artifactDir}`)
} finally {
  await browser?.close()
  next?.kill()
  mock.closeAllConnections()
  await new Promise((resolve) => mock.close(resolve))
}
