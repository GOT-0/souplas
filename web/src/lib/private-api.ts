import 'server-only'

import { createCipheriv, createDecipheriv, randomBytes } from 'node:crypto'
import { cookies } from 'next/headers'

export type SessionTokens = { access_token: string; refresh_token: string; expires_in: number; mfa_required: boolean }
export type Me = { id: string; email: string; display_name: string; status: string; email_verified: boolean; permissions: string[]; mfa_enabled: boolean; mfa_required: boolean }
export type Proposal = { id: string; author_id: string; title: string; summary: string; location: string | null; status: string; version: number }
export type Report = { id: string; proposal_id: string; title: string; body?: string; language: string; status: string; version: number; sources?: { label: string; url: string | null; notes: string | null }[] }
export type Translation = { language: string; slug: string; title: string; excerpt: string; body: string }
export type Publication = { id: string; title: string; source_report_id: string; status: string; version: number; languages: string[]; translations?: Translation[]; media?: { media_id: string; language: string; alt_text: string; is_cover: boolean }[] }
export type Media = { id: string; title: string; credit: string; license: string; status: string }
export type UserRecord = { id: string; email: string; display_name: string; status: string; email_verified: boolean; admin_approved: boolean; roles: string[] }
export type CommentRecord = { id: string; publication_id: string; author_display_name: string; body: string; language: string; status: string; version: number }
export type CommunityReport = { id: string; comment_id: string; category: string; reason: string; version: number; status: string }
export type Overview = { users: Record<string, number>; reports: Record<string, number>; publications: Record<string, number>; comments: Record<string, number>; community_reports: Record<string, number> }
export type AuditRecord = { event_id: string; domain: string; entity_type: string; entity_id: string | null; actor_id: string | null; action: string; version: number | null; occurred_at: string }

const apiOrigin = (process.env.SOUPLAS_API_URL ?? 'http://127.0.0.1:8000').replace(/\/$/, '')
const cookieName = 'souplas_session'

export class ApiError extends Error {
  constructor(public status: number, public detail?: string) { super(`API ${status}`) }
}

function key(): Buffer {
  const value = process.env.WEB_SESSION_KEY
  if (!value || !/^[A-Za-z0-9+/]{43}=$/.test(value)) throw new Error('WEB_SESSION_KEY doit être une clé base64 de 32 octets.')
  const decoded = Buffer.from(value, 'base64')
  if (decoded.length !== 32) throw new Error('WEB_SESSION_KEY doit contenir 32 octets.')
  return decoded
}

export function seal(tokens: SessionTokens): string {
  const iv = randomBytes(12)
  const cipher = createCipheriv('aes-256-gcm', key(), iv)
  const ciphertext = Buffer.concat([cipher.update(JSON.stringify(tokens)), cipher.final()])
  return Buffer.concat([iv, cipher.getAuthTag(), ciphertext]).toString('base64url')
}

function unseal(value: string): SessionTokens | null {
  try {
    const bytes = Buffer.from(value, 'base64url')
    if (bytes.length < 29) return null
    const decipher = createDecipheriv('aes-256-gcm', key(), bytes.subarray(0, 12))
    decipher.setAuthTag(bytes.subarray(12, 28))
    const result = JSON.parse(Buffer.concat([decipher.update(bytes.subarray(28)), decipher.final()]).toString()) as SessionTokens
    return typeof result.access_token === 'string' && typeof result.refresh_token === 'string' ? result : null
  } catch { return null }
}

export async function readSession(): Promise<SessionTokens | null> {
  const value = (await cookies()).get(cookieName)?.value
  return value ? unseal(value) : null
}

export async function writeSession(tokens: SessionTokens): Promise<void> {
  ;(await cookies()).set(cookieName, seal(tokens), {
    httpOnly: true, secure: process.env.NODE_ENV === 'production', sameSite: 'strict',
    path: '/', maxAge: 14 * 24 * 60 * 60,
  })
}

export async function clearSession(): Promise<void> { (await cookies()).delete(cookieName) }

export async function api<T>(path: string, init: RequestInit = {}, accessToken?: string): Promise<T> {
  const headers = new Headers(init.headers)
  if (accessToken) headers.set('Authorization', `Bearer ${accessToken}`)
  if (init.body && !(init.body instanceof FormData)) headers.set('Content-Type', 'application/json')
  const response = await fetch(`${apiOrigin}/api/v1${path}`, { ...init, headers, cache: 'no-store' })
  if (!response.ok) {
    const payload = await response.json().catch(() => null) as { detail?: unknown } | null
    throw new ApiError(response.status, typeof payload?.detail === 'string' ? payload.detail : undefined)
  }
  return response.status === 204 ? undefined as T : await response.json() as T
}

export async function protectedApi<T>(path: string, init: RequestInit = {}): Promise<T> {
  const session = await readSession()
  if (!session) throw new ApiError(401)
  return api<T>(path, init, session.access_token)
}

export async function actionApi<T>(path: string, init: RequestInit = {}): Promise<T> {
  let session = await readSession()
  if (!session) throw new ApiError(401)
  try { return await api<T>(path, init, session.access_token) }
  catch (error) {
    if (!(error instanceof ApiError) || error.status !== 401) throw error
    try {
      session = await api<SessionTokens>('/auth/refresh', { method: 'POST', body: JSON.stringify({ refresh_token: session.refresh_token }) })
    } catch { await clearSession(); throw new ApiError(401) }
    await writeSession(session)
    return api<T>(path, init, session.access_token)
  }
}

export function has(me: Me, permission: string): boolean { return me.permissions.includes(permission) }

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 401 && error.detail === 'Un code MFA est requis.') return 'Entrez le code de votre application d’authentification ou un code de récupération.'
    if (error.status === 400 && error.detail === 'Jeton invalide ou expire.') return 'Le jeton est invalide ou expiré. Demandez-en un nouveau.'
    if (error.status === 401) return 'Session expirée ou identifiants invalides.'
    if (error.status === 403) return 'Accès refusé. Vérifiez votre adresse ou activez la double authentification.'
    if (error.status === 404) return 'Élément introuvable.'
    if (error.status === 409) return 'Cette opération entre en conflit avec une modification récente. Rechargez la page.'
    if (error.status === 422) return 'Vérifiez les champs et réessayez.'
    if (error.status === 429) return 'Trop de tentatives. Réessayez plus tard.'
  }
  return 'Service momentanément indisponible.'
}
