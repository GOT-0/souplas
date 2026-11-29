import { NextRequest, NextResponse } from 'next/server'
import { ApiError, api, readSession, seal, type SessionTokens } from '@/lib/private-api'

export async function GET(request: NextRequest) {
  const target = request.nextUrl.searchParams.get('next') ?? '/redaction'
  const safeTarget = target === '/compte/commentaires' || /^\/redaction(?:\/[a-z0-9_-]+)*$/.test(target) ? target : '/redaction'
  const session = await readSession()
  const loginUrl = new URL('/compte/connexion', request.url)
  if (safeTarget === '/compte/commentaires') loginUrl.searchParams.set('next', safeTarget)
  if (!session) return NextResponse.redirect(loginUrl)
  try {
    const tokens = await api<SessionTokens>('/auth/refresh', { method: 'POST', body: JSON.stringify({ refresh_token: session.refresh_token }) })
    const response = NextResponse.redirect(new URL(safeTarget, request.url))
    response.cookies.set('souplas_session', seal(tokens), {
      httpOnly: true, secure: process.env.NODE_ENV === 'production', sameSite: 'strict', path: '/', maxAge: 14 * 24 * 60 * 60,
    })
    return response
  } catch (error) {
    if (!(error instanceof ApiError)) throw error
    const response = NextResponse.redirect(loginUrl)
    response.cookies.delete('souplas_session')
    return response
  }
}
