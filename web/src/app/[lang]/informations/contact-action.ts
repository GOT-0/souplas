'use server'

import { ApiError, api } from '@/lib/private-api'
import { isLanguage, type Language } from '@/lib/locale'

export type ContactState = { kind: 'idle' | 'success' | 'invalid' | 'failed' | 'limited' | 'invalidArticle' | 'conflict'; reference?: string }
export async function sendContact(language: Language, _previous: ContactState, form: FormData): Promise<ContactState> {
  if (!isLanguage(language)) return { kind: 'invalid' }
  const value = (name: string) => typeof form.get(name) === 'string' ? String(form.get(name)).trim() : ''
  const payload = { request_id: value('request_id'), language, name: value('name'), email: value('email'), subject: value('subject'), message: value('message'), website: value('website'), publication_id: value('publication_id') || null }
  try {
    const receipt = await api<{ reference: string }>('/contact/messages', { method: 'POST', body: JSON.stringify(payload) })
    return { kind: 'success', reference: receipt.reference }
  } catch (error) {
    if (error instanceof ApiError) {
      if (error.status === 429) return { kind: 'limited' }
      if (error.status === 422) return { kind: 'invalid' }
      if (error.status === 404) return { kind: 'invalidArticle' }
      if (error.status === 409) return { kind: 'conflict' }
    }
    return { kind: 'failed' }
  }
}
