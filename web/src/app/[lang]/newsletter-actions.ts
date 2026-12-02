'use server'

import { redirect } from 'next/navigation'

import type { Language } from '@/lib/locale'
import { proxyClientAddress } from '@/lib/client-address'

const apiOrigin = (process.env.SOUPLAS_API_URL ?? 'http://127.0.0.1:8000').replace(/\/$/, '')

export async function subscribeToNewsletter(language: Language, data: FormData): Promise<never> {
  const email = String(data.get('email') ?? '').trim()
  const consent = data.get('consent') === 'on'

  if (!email || !consent) redirect(`/${language}?newsletter=invalid#newsletter`)

  try {
    const clientAddress = await proxyClientAddress()
    const response = await fetch(`${apiOrigin}/api/v1/newsletter/subscribe`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...(clientAddress ? { 'X-Forwarded-For': clientAddress } : {}) },
      body: JSON.stringify({ email, language, consent }),
      cache: 'no-store',
    })
    if (!response.ok) return redirect(`/${language}?newsletter=unavailable#newsletter`)
  } catch {
    return redirect(`/${language}?newsletter=unavailable#newsletter`)
  }

  return redirect(`/${language}?newsletter=submitted#newsletter`)
}
