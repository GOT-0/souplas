'use server'

import { redirect } from 'next/navigation'

import { actionApi, ApiError } from '@/lib/private-api'
import { isLanguage, type Language } from '@/lib/locale'

export async function submitComment(language: Language, slug: string, publicationId: string, data: FormData): Promise<never> {
  if (!isLanguage(language) || !/^[0-9a-f-]{36}$/i.test(publicationId)) redirect('/')
  const articlePath = `/${language}/articles/${encodeURIComponent(slug)}`
  const body = String(data.get('body') ?? '').trim()
  if (!body || body.length > 5000) redirect(`${articlePath}?comment=invalid#comments-heading`)

  let outcome = 'pending'
  try {
    await actionApi(`/community/publications/${publicationId}/comments`, {
      method: 'POST',
      body: JSON.stringify({ language, body }),
    })
  } catch (error) {
    if (error instanceof ApiError) {
      if (error.status === 401) outcome = 'login'
      else if (error.status === 403) outcome = 'forbidden'
      else if (error.status === 429) outcome = 'limited'
      else if (error.status === 422) outcome = 'invalid'
      else outcome = 'unavailable'
    } else outcome = 'unavailable'
  }
  redirect(`${articlePath}?comment=${outcome}#comments-heading`)
}
