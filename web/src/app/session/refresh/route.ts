import { NextRequest, NextResponse } from 'next/server'
import { ApiError, readSession, refreshSession, seal } from '@/lib/private-api'
import { safeSessionTarget } from '@/lib/session-target'

function publicOrigin(request: NextRequest): string {
  const configured = process.env.SOUPLAS_PUBLIC_BASE_URL
  if (!configured) {
    if (process.env.NODE_ENV === 'production') throw new Error('SOUPLAS_PUBLIC_BASE_URL is required in production')
    return request.nextUrl.origin
  }
  const origin = new URL(configured)
  if (!['http:', 'https:'].includes(origin.protocol) || origin.username || origin.password || origin.pathname !== '/' || origin.search || origin.hash || ['0.0.0.0', '[::]'].includes(origin.hostname)) {
    throw new Error('SOUPLAS_PUBLIC_BASE_URL must be an origin')
  }
  if (process.env.NODE_ENV === 'production' && origin.protocol !== 'https:' && !['localhost', '127.0.0.1'].includes(origin.hostname)) {
    throw new Error('SOUPLAS_PUBLIC_BASE_URL must use HTTPS in production')
  }
  return origin.origin
}

export async function GET(request: NextRequest) {
  const safeTarget = safeSessionTarget(request.nextUrl.searchParams.get('next'))
  const origin = publicOrigin(request)
  const session = await readSession()
  const loginUrl = new URL('/compte/connexion', origin)
  if (safeTarget === '/compte/commentaires') loginUrl.searchParams.set('next', safeTarget)
  if (!session) return NextResponse.redirect(loginUrl)
  try {
    const tokens = await refreshSession(session.refresh_token)
    const response = NextResponse.redirect(new URL(safeTarget, origin))
    response.cookies.set('souplas_session', seal(tokens), {
      httpOnly: true, secure: process.env.NODE_ENV === 'production', sameSite: 'strict', path: '/', maxAge: 14 * 24 * 60 * 60,
    })
    return response
  } catch (error) {
    if (!(error instanceof ApiError && error.status === 401)) {
      return new NextResponse('Le renouvellement de session est momentanément indisponible. Réessayez.', {
        status: 503, headers: { 'Cache-Control': 'no-store', 'Retry-After': '5' },
      })
    }
    const response = NextResponse.redirect(loginUrl)
    response.cookies.delete('souplas_session')
    return response
  }
}
