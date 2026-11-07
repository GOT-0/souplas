import { NextRequest, NextResponse } from 'next/server'
import { ApiError, api, readSession, seal, type SessionTokens } from '@/lib/private-api'

export async function GET(request: NextRequest) {
  const target = request.nextUrl.searchParams.get('next') ?? '/redaction'
  const safeTarget = target === '/compte/mfa' ? target : '/redaction'
  const session = await readSession()
  if (!session) return NextResponse.redirect(new URL('/compte/connexion', request.url))
  try {
    const tokens = await api<SessionTokens>('/auth/refresh', { method: 'POST', body: JSON.stringify({ refresh_token: session.refresh_token }) })
    const response = NextResponse.redirect(new URL(safeTarget, request.url))
    response.cookies.set('souplas_session', seal(tokens), {
      httpOnly: true, secure: process.env.NODE_ENV === 'production', sameSite: 'strict', path: '/', maxAge: 14 * 24 * 60 * 60,
    })
    return response
  } catch (error) {
    if (!(error instanceof ApiError)) throw error
    const response = NextResponse.redirect(new URL('/compte/connexion', request.url))
    response.cookies.delete('souplas_session')
    return response
  }
}
