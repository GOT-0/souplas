'use server'

import { revalidatePath } from 'next/cache'
import { redirect } from 'next/navigation'

import { actionApi, api, ApiError, ensureGuestToken, readSession } from '@/lib/private-api'
import { isLanguage, type Language } from '@/lib/locale'
import type { PublicComment } from '@/lib/publications'

type InteractionResult<T> = { ok: true; value: T } | { ok: false; error: 'invalid' | 'limited' | 'stale' | 'unavailable' }
function interactionError(error: unknown): InteractionResult<never> {
  if (error instanceof ApiError) {
    if (error.status === 429) return { ok: false, error: 'limited' }
    if (error.status === 409 || error.status === 404) return { ok: false, error: 'stale' }
    if (error.status === 422 || error.status === 400) return { ok: false, error: 'invalid' }
  }
  return { ok: false, error: 'unavailable' }
}

export async function postInteractionComment(
  language: Language, publicationId: string, form: FormData,
): Promise<InteractionResult<PublicComment>> {
  const body = String(form.get('body') ?? '').trim()
  const pseudonym = String(form.get('pseudonym') ?? '').trim()
  const parentId = String(form.get('parent_id') ?? '').trim()
  const parentVersion = Number(form.get('parent_version'))
  if (!isLanguage(language) || !/^[0-9a-f-]{36}$/i.test(publicationId) || !body || body.length > 5000 || (parentId && (!/^[0-9a-f-]{36}$/i.test(parentId) || !Number.isSafeInteger(parentVersion) || parentVersion < 1))) return { ok: false, error: 'invalid' }
  try {
    const payload = { language, body, ...(parentId ? { parent_id: parentId, parent_version: parentVersion } : {}) }
    if (await readSession()) {
      return { ok: true, value: await actionApi<PublicComment>(`/community/publications/${publicationId}/comments`, { method: 'POST', body: JSON.stringify(payload) }) }
    }
    if (pseudonym.length < 2 || pseudonym.length > 100) return { ok: false, error: 'invalid' }
    const token = await ensureGuestToken()
    return { ok: true, value: await api<PublicComment>(`/community/guest/publications/${publicationId}/comments`, {
      method: 'POST', headers: { 'X-Guest-Token': token }, body: JSON.stringify({ ...payload, pseudonym }),
    }) }
  } catch (error) { return interactionError(error) }
}

export async function postInteractionReport(commentId: string, form: FormData): Promise<InteractionResult<boolean>> {
  const expected_version = Number(form.get('version'))
  const category = String(form.get('category') ?? '')
  const reason = String(form.get('reason') ?? '').trim()
  if (!/^[0-9a-f-]{36}$/i.test(commentId) || !Number.isSafeInteger(expected_version) || expected_version < 1 || !['spam','abuse','hate','off_topic','other'].includes(category) || !reason || reason.length > 2000) return { ok: false, error: 'invalid' }
  try {
    const body = JSON.stringify({ expected_version, category, reason })
    if (await readSession()) await actionApi(`/community/comments/${commentId}/reports`, { method: 'POST', body })
    else await api(`/community/guest/comments/${commentId}/reports`, { method: 'POST', headers: { 'X-Guest-Token': await ensureGuestToken() }, body })
    return { ok: true, value: true }
  } catch (error) { return interactionError(error) }
}

export async function setInteractionLike(
  language: Language, publicationId: string, active: boolean,
): Promise<InteractionResult<boolean>> {
  if (!isLanguage(language) || !/^[0-9a-f-]{36}$/i.test(publicationId)) return { ok: false, error: 'invalid' }
  try {
    const path = `/community/${await readSession() ? '' : 'guest/'}publications/${publicationId}/likes/me?language=${language}`
    const method = active ? 'PUT' : 'DELETE'
    if (await readSession()) await actionApi(path, { method })
    else await api(path, { method, headers: { 'X-Guest-Token': await ensureGuestToken() } })
    return { ok: true, value: active }
  } catch (error) { return interactionError(error) }
}

export async function submitComment(language: Language, slug: string, publicationId: string, data: FormData): Promise<never> {
  if (!isLanguage(language) || !/^[0-9a-f-]{36}$/i.test(publicationId)) redirect('/')
  const articlePath = `/${language}/articles/${encodeURIComponent(slug)}`
  const body = String(data.get('body') ?? '').trim()
  const parentId = String(data.get('parent_id') ?? '').trim()
  const parentVersion = Number(data.get('parent_version'))
  if (!body || body.length > 5000) redirect(`${articlePath}?comment=invalid#comments-heading`)
  if (parentId && (!/^[0-9a-f-]{36}$/i.test(parentId) || !Number.isSafeInteger(parentVersion) || parentVersion < 1)) redirect(`${articlePath}?comment=invalid#comments-heading`)

  let outcome = 'pending'
  try {
    await actionApi(`/community/publications/${publicationId}/comments`, {
      method: 'POST',
      body: JSON.stringify({ language, body, ...(parentId ? { parent_id: parentId, parent_version: parentVersion } : {}) }),
    })
  } catch (error) {
    if (error instanceof ApiError) {
      if (error.status === 401) outcome = 'login'
      else if (error.status === 403) outcome = 'forbidden'
      else if (error.status === 429) outcome = 'limited'
      else if ([400, 404, 409].includes(error.status)) outcome = 'stale'
      else if (error.status === 422) outcome = 'invalid'
      else outcome = 'unavailable'
    } else outcome = 'unavailable'
  }
  redirect(`${articlePath}?comment=${outcome}#comments-heading`)
}

export async function submitReport(language: Language, slug: string, commentId: string, data: FormData): Promise<never> {
  if (!isLanguage(language) || !/^[0-9a-f-]{36}$/i.test(commentId)) redirect('/')
  const articlePath = `/${language}/articles/${encodeURIComponent(slug)}`
  const version = Number(data.get('version'))
  const category = String(data.get('category') ?? '')
  const reason = String(data.get('reason') ?? '').trim()
  const categories = ['spam', 'abuse', 'hate', 'off_topic', 'other']
  if (!Number.isSafeInteger(version) || version < 1 || !categories.includes(category) || !reason || reason.length > 2000) redirect(`${articlePath}?report=invalid#comments-heading`)

  let outcome = 'sent'
  try {
    await actionApi(`/community/comments/${commentId}/reports`, {
      method: 'POST',
      body: JSON.stringify({ expected_version: version, category, reason }),
    })
  } catch (error) {
    if (error instanceof ApiError) {
      if (error.status === 401) outcome = 'login'
      else if (error.status === 403) outcome = 'forbidden'
      else if (error.status === 409) outcome = 'stale'
      else if (error.status === 429) outcome = 'limited'
      else if (error.status === 400) outcome = 'invalid'
      else if (error.status === 422) outcome = 'invalid'
      else outcome = 'unavailable'
    } else outcome = 'unavailable'
  }
  redirect(`${articlePath}?report=${outcome}#comments-heading`)
}

export async function toggleLike(language: Language, slug: string, publicationId: string, liked: boolean): Promise<never> {
  if (!isLanguage(language) || !/^[0-9a-f-]{36}$/i.test(publicationId)) redirect('/')
  const articlePath = `/${language}/articles/${encodeURIComponent(slug)}`
  let outcome = ''
  try {
    await actionApi(`/community/publications/${publicationId}/likes/me?language=${language}`, {
      method: liked ? 'DELETE' : 'PUT',
    })
    revalidatePath(articlePath)
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) outcome = 'login'
    else if (error instanceof ApiError && error.status === 403) outcome = 'forbidden'
    else outcome = 'unavailable'
  }
  redirect(`${articlePath}${outcome ? `?like=${outcome}` : ''}#article-actions`)
}
