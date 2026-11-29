import { NextRequest, NextResponse } from 'next/server'

export async function GET(request: NextRequest) {
  const language = request.nextUrl.searchParams.get('language')
  const offsetValue = request.nextUrl.searchParams.get('offset') ?? '0'
  if (!['fr', 'ht', 'en'].includes(language ?? '') || !/^(0|[1-9][0-9]{0,5})$/.test(offsetValue)) {
    return NextResponse.json({ detail: 'Paramètres invalides.' }, { status: 400 })
  }
  const origin = (process.env.SOUPLAS_API_URL ?? 'http://127.0.0.1:8000').replace(/\/$/, '')
  try {
    const response = await fetch(`${origin}/api/v1/publications?language=${language}&limit=20&offset=${offsetValue}`, { cache: 'no-store' })
    if (!response.ok) return NextResponse.json({ detail: 'Publications indisponibles.' }, { status: 503 })
    return NextResponse.json(await response.json(), { headers: { 'Cache-Control': 'no-store' } })
  } catch {
    return NextResponse.json({ detail: 'Publications indisponibles.' }, { status: 503 })
  }
}
