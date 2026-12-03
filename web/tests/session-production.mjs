import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { createCipheriv, randomBytes } from 'node:crypto'
import { createServer } from 'node:http'
import { join } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'

const root = process.cwd()
const sessionKey = randomBytes(32)
let refreshCalls = 0

function cookie(refreshToken, accessToken = 'expired-access') {
  const iv = randomBytes(12)
  const cipher = createCipheriv('aes-256-gcm', sessionKey, iv)
  const ciphertext = Buffer.concat([cipher.update(JSON.stringify({
    access_token: accessToken, refresh_token: refreshToken, expires_in: 900,
  })), cipher.final()])
  return `souplas_session=${Buffer.concat([iv, cipher.getAuthTag(), ciphertext]).toString('base64url')}`
}

function json(response, status, body) {
  response.writeHead(status, { 'content-type': 'application/json' })
  response.end(JSON.stringify(body))
}

const api = createServer(async (request, response) => {
  const url = new URL(request.url ?? '/', 'http://localhost')
  if (url.pathname === '/api/v1/auth/refresh') {
    const chunks = []
    for await (const chunk of request) chunks.push(chunk)
    const { refresh_token: refreshToken } = JSON.parse(Buffer.concat(chunks).toString())
    if (refreshToken === 'transient-refresh') return json(response, 503, { detail: 'Temporary failure' })
    if (refreshToken !== 'old-refresh') return json(response, 401, { detail: 'Session expirée' })
    refreshCalls += 1
    await delay(100)
    if (refreshCalls > 1) return json(response, 401, { detail: 'Refresh token replay' })
    return json(response, 200, {
      access_token: 'current-access', refresh_token: 'current-refresh', expires_in: 900,
    })
  }
  if (url.pathname === '/api/v1/auth/me') {
    if (request.headers.authorization !== 'Bearer current-access') return json(response, 401, { detail: 'Access token expired' })
    return json(response, 200, {
      id: '00000000-0000-4000-8000-000000000001', email: 'editor@example.test',
      display_name: 'Éditrice', status: 'active', email_verified: true,
      permissions: ['reporting.propose', 'reporting.read_own'],
    })
  }
  if (url.pathname === '/api/v1/reporting/proposals') {
    if (request.headers.authorization !== 'Bearer current-access') return json(response, 401, { detail: 'Access token expired' })
    return json(response, 200, [])
  }
  return json(response, 404, { detail: 'Not found' })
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
try {
  await new Promise(resolve => api.listen(0, '127.0.0.1', resolve))
  const apiAddress = api.address()
  assert(apiAddress && typeof apiAddress !== 'string')
  const sitePort = await freePort()
  const base = `http://127.0.0.1:${sitePort}`
  next = spawn(process.execPath, [join(root, 'node_modules', 'next', 'dist', 'bin', 'next'), 'start', '-H', '0.0.0.0', '-p', String(sitePort)], {
    cwd: root,
    env: {
      ...process.env, SOUPLAS_API_URL: `http://127.0.0.1:${apiAddress.port}`,
      SOUPLAS_PUBLIC_BASE_URL: 'https://souplas.ht',
      SOUPLAS_TRUST_PROXY_HEADERS: '1', WEB_SESSION_KEY: sessionKey.toString('base64'),
    },
    stdio: 'ignore', windowsHide: true,
  })
  let ready = false
  for (let attempt = 0; attempt < 80; attempt++) {
    try { if ((await fetch(base + '/compte/connexion')).ok) { ready = true; break } } catch { /* wait for Next.js */ }
    await delay(300)
  }
  assert(ready, 'Next.js did not start')

  const proxyHeaders = {
    // Reproduce the internal bind address that previously leaked into Location.
    host: `0.0.0.0:${sitePort}`, 'x-forwarded-host': 'souplas.ht',
    'x-forwarded-proto': 'https', 'x-souplas-client-ip': '203.0.113.12',
  }
  const currentPath = '/redaction/propositions?filtre=mes-sujets'
  const oldCookie = cookie('old-refresh')
  const expiredPage = await fetch(base + currentPath, {
    headers: { ...proxyHeaders, cookie: oldCookie }, redirect: 'manual',
  })
  assert.equal(expiredPage.status, 307)
  assert(new URL(expiredPage.headers.get('location'), base).pathname === '/session/refresh')
  assert.equal(new URL(expiredPage.headers.get('location'), base).searchParams.get('next'), currentPath)

  const refreshUrl = base + '/session/refresh?next=' + encodeURIComponent(currentPath)
  const refreshRequests = Array.from({ length: 3 }, () => fetch(refreshUrl, {
    headers: { ...proxyHeaders, cookie: oldCookie }, redirect: 'manual',
  }))
  const refreshed = await Promise.all(refreshRequests)
  for (const response of refreshed) {
    assert.equal(response.status, 307)
    assert.equal(response.headers.get('location'), 'https://souplas.ht' + currentPath)
    assert.match(response.headers.get('set-cookie') ?? '', /souplas_session=.*Secure/i)
  }
  assert.equal(refreshCalls, 1, 'concurrent refreshes must rotate the token once')
  const lateRefresh = await fetch(refreshUrl, {
    headers: { ...proxyHeaders, cookie: oldCookie }, redirect: 'manual',
  })
  assert.equal(lateRefresh.headers.get('location'), 'https://souplas.ht' + currentPath)
  assert.equal(refreshCalls, 1, 'a slightly delayed request must reuse the rotated session')

  const rotatedCookie = refreshed[0].headers.get('set-cookie')?.split(';', 1)[0]
  assert(rotatedCookie)
  const resumedPage = await fetch(base + currentPath, {
    headers: { ...proxyHeaders, cookie: rotatedCookie }, redirect: 'manual',
  })
  assert.equal(resumedPage.status, 200)
  assert.match(await resumedPage.text(), /Propositions/)

  const transient = await fetch(refreshUrl, {
    headers: { ...proxyHeaders, cookie: cookie('transient-refresh') }, redirect: 'manual',
  })
  assert.equal(transient.status, 503)
  assert.equal(transient.headers.get('set-cookie'), null)

  const invalid = await fetch(refreshUrl, {
    headers: { ...proxyHeaders, cookie: cookie('invalid-refresh') }, redirect: 'manual',
  })
  assert.equal(invalid.status, 307)
  assert.equal(invalid.headers.get('location'), 'https://souplas.ht/compte/connexion')
  assert.match(invalid.headers.get('set-cookie') ?? '', /souplas_session=;/)

  const unsafe = await fetch(base + '/session/refresh?next=' + encodeURIComponent('//evil.example'), {
    headers: proxyHeaders, redirect: 'manual',
  })
  assert.equal(unsafe.headers.get('location'), 'https://souplas.ht/compte/connexion')
  console.log('Production session refresh passed: public origin, page, concurrency, authentication, failures.')
} finally {
  next?.kill()
  await new Promise(resolve => api.close(resolve))
}
