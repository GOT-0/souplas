import type { RichDocument, EditorialMedia } from './rich-text'
import 'server-only'

import { createCipheriv, createDecipheriv, createHash, randomBytes } from 'node:crypto'
import { cookies, headers } from 'next/headers'
import { redirect } from 'next/navigation'
import { proxyClientAddress } from './client-address'
import { safeSessionTarget } from './session-target'

export type SessionTokens = { access_token: string; refresh_token: string; expires_in: number }
export type Me = { id: string; email: string; display_name: string; status: string; email_verified: boolean; permissions: string[]; avatar_url?: string | null; created_at?: string; preferred_language?: 'fr' | 'ht' | 'en'; notification_email_enabled?: boolean; deletion_requested_at?: string | null }
export type Proposal = { id: string; author_id: string; title: string; summary: string; location: string | null; status: string; version: number }
export type Report = { id: string; proposal_id: string; created_by: string; title: string; body?: string; language: string; status: string; version: number; sources?: { label: string; url: string | null; notes: string | null }[] }
export type ReportingEvent = { id: string; actor_id: string; action: string; details: Record<string, unknown>; occurred_at: string }
export type Translation = { body_document?: RichDocument | null; public_references?: string; references_document?: RichDocument | null; language: string; slug: string; title: string; excerpt: string; body: string }
export type TranslationWorkflow = { language: string; status: string; assigned_to: string | null; source_version: number | null; instructions: string | null; due_at: string | null; submitted_by: string | null; approved_by: string | null; approved_version: number | null; published_version: number | null; first_published_at: string | null; published_at: string | null }
export type AssignedTranslation = { publication_id: string; version: number; translation: Translation; reference: Translation; workflow: TranslationWorkflow; media?: EditorialMedia[]; reference_media?: EditorialMedia[] }
export type EditorialNotification = { publication_id: string; version: number; action: string; language: string | null; occurred_at: string; reason: string | null }
export type Publication = { signature?: string | null; first_published_at?: string | null; editor_display_name?: string | null; reporter_display_name?: string | null; id: string; title: string; original_language: string; source_report_id: string | null; source_report_version: number | null; created_by: string; submitted_by: string | null; status: string; version: number; published_version?: number | null; languages: string[]; geographic_scope?: string | null; category?: string | null; topics?: string[]; country_code?: string | null; department_code?: string | null; locality?: string | null; legacy_category?: string | null; geography_needs_review?: boolean; translations?: Translation[]; translation_workflows?: TranslationWorkflow[]; media?: { media_id: string; language: string; alt_text: string; caption?: string | null; position?: number; is_cover: boolean }[] }
export type PublicationRevision = { version: number; actor_id: string; created_at: string; snapshot: Publication }
export type PublicationEvent = { version: number; actor_id: string; action: string; details: Record<string, unknown>; occurred_at: string }
export type WithdrawalRequest = {
  id: string; publication_id: string; publication_title: string; public_version: number
  status: 'pending' | 'accepted' | 'refused'; reason: string; requested_at: string
  decided_at: string | null; decision_reason: string | null; decision_public_version: number | null
}
export type Media = { id: string; title: string; credit: string; license: string; status: string }
export type UserRecord = { id: string; email: string; display_name: string; status: string; email_verified: boolean; admin_approved: boolean; roles: string[] }
export type CommentRecord = { id: string; publication_id: string; author_display_name: string; body: string; language: string; status: string; version: number }
export type CommunityReport = { id: string; comment_id: string; comment_version: number; category: string; reason: string; version: number; status: string }
export type NewsletterArticle = { publication_id: string; source_revision: number; position: number; slug: string; title: string; excerpt: string }
export type NewsletterCampaign = { id: string; language: 'fr' | 'ht' | 'en'; subject: string; introduction: string; status: 'draft' | 'queued' | 'cancelled'; version: number; created_by: string; queued_by: string | null; queued_at: string | null; recipient_count: number; created_at: string; updated_at: string; articles: NewsletterArticle[]; deliveries: Record<string, number> }
export type NewsletterEvent = { version: number; action: string; details: Record<string, unknown>; occurred_at: string }
export type Advertisement = { id: string; created_by: string; advertiser_name: string; headline: string; description: string; destination_url: string; language: 'fr' | 'ht' | 'en'; placement: 'homepage' | 'article' | 'sidebar'; priority: number; media_id: string | null; alt_text: string | null; starts_at: string; ends_at: string; status: 'draft' | 'active' | 'paused' | 'archived'; version: number; activated_by: string | null; activated_at: string | null; created_at: string; updated_at: string }
export type AdvertisementEvent = { id: string; actor_id: string; version: number; action: string; details: { reason?: string | null; snapshot?: Record<string, unknown> }; occurred_at: string }
export type ArticleStatistic = { day: string; publication_id: string; language: string; source_version: number; views: number }
export type AudienceCount = { name: string; views: number }
export type AudienceDay = { day: string; views: number }
export type SiteAudience = { start: string; end: string; page_measurement_started: string; page_coverage_complete: boolean; total_views: number; article_views: number; other_page_views: number; previous_total_views: number | null; daily: AudienceDay[]; by_language: AudienceCount[]; by_page_type: AudienceCount[]; top_articles: { publication_id: string; title: string; views: number }[] }
export type ArticleAudience = { publication_id: string; title: string; start: string; end: string; total_views: number; daily: AudienceDay[]; by_language: AudienceCount[]; by_version: AudienceCount[]; active_likes: number; public_comments: number }
export type AudienceArticleOption = { publication_id: string; title: string }
export type AdvertisementStatistic = { day: string; advertisement_id: string; language: string; source_version: number; impressions: number; clicks: number }
export type Overview = { users: Record<string, number>; reports: Record<string, number>; publications: Record<string, number>; live_languages: Record<string, number>; comments: Record<string, number>; community_reports: Record<string, number>; subscribers: Record<string, number>; newsletter_deliveries: Record<string, number>; advertisements: Record<string, number> }
export type AuditRecord = { event_id: string; domain: string; entity_type: string; entity_id: string | null; actor_id: string | null; action: string; version: number | null; occurred_at: string }

const apiOrigin = (process.env.SOUPLAS_API_URL ?? 'http://127.0.0.1:8000').replace(/\/$/, '')
const cookieName = 'souplas_session'
const guestCookieName = 'souplas_guest'

export class ApiError extends Error {
  constructor(public status: number, public detail?: string, public fields?: string[]) { super(`API ${status}`) }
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

export async function readGuestToken(): Promise<string | null> {
  const value = (await cookies()).get(guestCookieName)?.value
  if (!value) return null
  try {
    const bytes = Buffer.from(value, 'base64url')
    if (bytes.length < 29) return null
    const decipher = createDecipheriv('aes-256-gcm', key(), bytes.subarray(0, 12))
    decipher.setAuthTag(bytes.subarray(12, 28))
    const token = Buffer.concat([decipher.update(bytes.subarray(28)), decipher.final()]).toString()
    return /^[A-Za-z0-9_-]{40,80}$/.test(token) ? token : null
  } catch { return null }
}

export async function ensureGuestToken(): Promise<string> {
  const current = await readGuestToken()
  if (current) return current
  const token = randomBytes(32).toString('base64url')
  const iv = randomBytes(12)
  const cipher = createCipheriv('aes-256-gcm', key(), iv)
  const ciphertext = Buffer.concat([cipher.update(token), cipher.final()])
  ;(await cookies()).set(guestCookieName, Buffer.concat([iv, cipher.getAuthTag(), ciphertext]).toString('base64url'), {
    httpOnly: true, secure: process.env.NODE_ENV === 'production', sameSite: 'strict',
    path: '/', maxAge: 365 * 24 * 60 * 60,
  })
  return token
}

export async function api<T>(path: string, init: RequestInit = {}, accessToken?: string): Promise<T> {
  const requestHeaders = new Headers(init.headers)
  if (accessToken) requestHeaders.set('Authorization', `Bearer ${accessToken}`)
  if (init.body && !(init.body instanceof FormData)) requestHeaders.set('Content-Type', 'application/json')
  const clientAddress = await proxyClientAddress()
  if (clientAddress) requestHeaders.set('X-Forwarded-For', clientAddress)
  const response = await fetch(`${apiOrigin}/api/v1${path}`, { ...init, headers: requestHeaders, cache: 'no-store' })
  if (!response.ok) {
    const payload = await response.json().catch(() => null) as { detail?: unknown } | null
    const fields = Array.isArray(payload?.detail) ? payload.detail.flatMap(issue => {
      if (!issue || typeof issue !== 'object' || !('loc' in issue) || !Array.isArray(issue.loc)) return []
      const field = issue.loc.findLast((part: unknown) => typeof part === 'string' && part !== 'body')
      return typeof field === 'string' ? [field] : []
    }) : undefined
    throw new ApiError(response.status, typeof payload?.detail === 'string' ? payload.detail : undefined, fields)
  }
  return response.status === 204 ? undefined as T : await response.json() as T
}

async function sessionReturnTo(returnTo?: string): Promise<string> {
  if (returnTo) return safeSessionTarget(returnTo)
  const path = (await headers()).get('x-souplas-pathname')
  return safeSessionTarget(path)
}

// Refresh tokens rotate on every use. Share a recent result so parallel requests
// carrying the same encrypted browser cookie cannot trigger replay revocation.
const refreshes = new Map<string, Promise<string>>()

export async function refreshSession(refreshToken: string): Promise<SessionTokens> {
  const tokenId = createHash('sha256').update(refreshToken).digest('hex')
  let pending = refreshes.get(tokenId)
  if (!pending) {
    pending = api<SessionTokens>('/auth/refresh', {
      method: 'POST', body: JSON.stringify({ refresh_token: refreshToken }),
    }).then(seal)
    refreshes.set(tokenId, pending)
    const operation = pending
    void operation.then(
      () => {
        const timer = setTimeout(() => {
          if (refreshes.get(tokenId) === operation) refreshes.delete(tokenId)
        }, 5000)
        timer.unref()
      },
      () => { if (refreshes.get(tokenId) === operation) refreshes.delete(tokenId) },
    )
  }
  const tokens = unseal(await pending)
  if (!tokens) throw new ApiError(401)
  return tokens
}

export async function protectedApi<T>(path: string, init: RequestInit = {}, returnTo?: string): Promise<T> {
  const session = await readSession()
  if (!session) redirect(`/session/refresh?next=${encodeURIComponent(await sessionReturnTo(returnTo))}`)
  try { return await api<T>(path, init, session.access_token) }
  catch (error) {
    if (error instanceof ApiError && error.status === 401) redirect(`/session/refresh?next=${encodeURIComponent(await sessionReturnTo(returnTo))}`)
    throw error
  }
}

export async function actionApi<T>(path: string, init: RequestInit = {}): Promise<T> {
  let session = await readSession()
  if (!session) throw new ApiError(401)
  try { return await api<T>(path, init, session.access_token) }
  catch (error) {
    if (!(error instanceof ApiError) || error.status !== 401) throw error
    try {
      session = await refreshSession(session.refresh_token)
    } catch (refreshError) {
      if (refreshError instanceof ApiError && refreshError.status === 401) {
        await clearSession()
        throw new ApiError(401)
      }
      throw refreshError
    }
    await writeSession(session)
    return api<T>(path, init, session.access_token)
  }
}

export function has(me: Me, permission: string): boolean { return me.permissions.includes(permission) }

export function errorMessage(error: unknown): string {
  if (error instanceof Error && error.message === 'Décrivez l’image sélectionnée dans le texte alternatif.') return error.message
  if (error instanceof ApiError) {
    if (error.status === 400 && error.detail === 'Jeton invalide ou expire.') return 'Le jeton est invalide ou expiré. Demandez-en un nouveau.'
    if (error.status === 401) return 'Session expirée ou identifiants invalides.'
    if (error.status === 403) return 'Action refusée : vérifiez vos droits et les règles de validation indépendante.'
    if (error.status === 404) return 'Élément introuvable.'
    if (error.status === 409) return 'Cette opération est en conflit avec l’état actuel. Vérifiez la version, les positions et les éléments déjà associés avant de réessayer.'
    if (error.status === 413) return 'Image trop volumineuse. Choisissez un fichier de 10 Mo maximum et de 20 millions de pixels maximum.'
    if (error.status === 422 && error.detail === 'Image invalide. Utiliser une image JPEG, PNG ou WebP non animee.') return 'Image invalide. Utilisez un fichier JPEG, PNG ou WebP non animé.'
    if (error.status === 422) return 'Vérifiez les champs et réessayez.'
    if (error.status === 429) return 'Trop de tentatives. Réessayez plus tard.'
  }
  return 'Service momentanément indisponible.'
}
