import { readSession } from './private-api'

export async function privateImage(path: string): Promise<Response> {
  const session = await readSession()
  if (!session) return new Response(null, { status: 401 })
  try {
    const origin = (process.env.SOUPLAS_API_URL ?? 'http://127.0.0.1:8000').replace(/\/$/, '')
    const response = await fetch(`${origin}/api/v1${path}`, { headers: { Authorization: `Bearer ${session.access_token}` }, cache: 'no-store' })
    if (!response.ok) return new Response(null, { status: response.status })
    const type = response.headers.get('content-type')?.split(';')[0] ?? ''
    if (!['image/jpeg', 'image/png', 'image/webp'].includes(type)) return new Response(null, { status: 502 })
    return new Response(response.body, { headers: { 'Content-Type': type, 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff', 'Content-Security-Policy': "default-src 'none'; sandbox" } })
  } catch { return new Response(null, { status: 503 }) }
}
