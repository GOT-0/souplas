import { type NextRequest, NextResponse } from 'next/server'

export function proxy(request: NextRequest) {
  const headers = new Headers(request.headers)
  headers.set('x-souplas-pathname', request.nextUrl.pathname + request.nextUrl.search)
  return NextResponse.next({ request: { headers } })
}

export const config = { matcher: ['/redaction/:path*', '/compte/profil', '/compte/parametres', '/compte/commentaires', '/fr/:path*', '/ht/:path*', '/en/:path*'] }
