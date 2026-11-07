import type { NextRequest } from 'next/server'

export const dynamic = 'force-dynamic'

const mediaTypes = new Set(['image/jpeg', 'image/png', 'image/webp'])
const uuidPattern = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i

export async function GET(
  _request: NextRequest,
  { params }: { params: Promise<{ id: string }> },
): Promise<Response> {
  const { id } = await params
  if (!uuidPattern.test(id)) return new Response(null, { status: 404 })

  const apiOrigin = (process.env.SOUPLAS_API_URL ?? 'http://127.0.0.1:8000').replace(/\/$/, '')
  try {
    const upstream = await fetch(`${apiOrigin}/api/v1/media/${id}/content`, { cache: 'no-store' })
    if (!upstream.ok) return new Response(null, { status: upstream.status })
    const contentType = upstream.headers.get('content-type')?.split(';')[0] ?? ''
    if (!mediaTypes.has(contentType)) return new Response(null, { status: 502 })
    return new Response(upstream.body, {
      headers: {
        'Content-Type': contentType,
        'Cache-Control': 'no-store',
        'X-Content-Type-Options': 'nosniff',
      },
    })
  } catch {
    return new Response(null, { status: 503 })
  }
}
