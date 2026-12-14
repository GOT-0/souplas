import type { RichDocument } from './rich-text'
import 'server-only'

import type { Language } from './locale'
import type { EditorialCategory, EditorialRubric, EditorialTopic, GeographicScope } from './taxonomy'

export type PublicationSummary = {
  id: string
  language: Language
  slug: string
  title: string
  excerpt: string
  published_at: string
  author_display_name?: string | null
  public_updated_at?: string | null
  publication_date_is_estimated?: boolean
  geographic_scope?: GeographicScope | null
  category?: EditorialCategory | null
  topics?: EditorialTopic[]
  country_code?: string | null
  department_code?: string | null
  locality?: string | null
  continent?: string | null
}

export type PublicMedia = {
  media_id: string
  is_cover: boolean
  position: number
  alt_text: string
  caption: string | null
  credit: string
  license: string
  width: number
  height: number
  url: string
}

export type Publication = PublicationSummary & { body_document?: RichDocument | null; public_references?: string; references_document?: RichDocument | null; body: string; media: PublicMedia[]; available_languages?: Partial<Record<Language, string>> }

export type PublicPublicationCard = PublicationSummary & {
  author_display_name: string | null
  cover_media: PublicMedia | null
}

export type PublicPublicationPage = {
  items: PublicPublicationCard[]
  total: number
  limit: number
  offset: number
}

export type PublicComment = {
  id: string
  parent_id: string | null
  version: number
  author_display_name: string
  body: string
  created_at: string
}

const apiOrigin = (process.env.SOUPLAS_API_URL ?? 'http://127.0.0.1:8000').replace(/\/$/, '')

export type Country = { code: string; alpha3: string; name: string; continent: string }
export type Department = { code: string; name: string }

async function apiGet<T>(path: string): Promise<T | null> {
  const response = await fetch(`${apiOrigin}/api/v1${path}`, { cache: 'no-store' })
  if (response.status === 404) return null
  if (!response.ok) throw new Error(`Public API returned ${response.status}`)
  return (await response.json()) as T
}

export async function getCountries(): Promise<Country[]> { return (await apiGet<Country[]>('/publications/geography/countries')) ?? [] }
export async function getDepartments(): Promise<Department[]> { return (await apiGet<Department[]>('/publications/geography/departments')) ?? [] }

export type PublicationFilter = { geographic_scope?: GeographicScope; category?: EditorialCategory; topic?: EditorialTopic; department_code?: string; country_code?: string; continent?: string; published_from?: string; published_to?: string; major_issues?: boolean }

export async function listPublications(language: Language, offset: number, filter: PublicationFilter = {}): Promise<PublicationSummary[]> {
  const query = new URLSearchParams({ language, limit: '11', offset: String(offset) })
  for (const [key, value] of Object.entries(filter)) if (value !== undefined) query.set(key, String(value))
  return (await apiGet<PublicationSummary[]>(`/publications?${query}`)) ?? []
}

export async function homepagePublications(language: Language): Promise<PublicPublicationCard[]> {
  return (await apiGet<PublicPublicationCard[]>(`/publications/homepage?language=${language}`)) ?? []
}

export async function searchPublications(
  language: Language,
  offset: number,
  options: { query?: string; rubric?: EditorialRubric; geographic_scope?: GeographicScope; department_code?: string; country_code?: string; continent?: string; published_from?: string; published_to?: string; limit?: number } = {},
): Promise<PublicPublicationPage> {
  const query = new URLSearchParams({
    language,
    limit: String(options.limit ?? 12),
    offset: String(offset),
  })
  if (options.query) query.set('q', options.query)
  if (options.rubric) query.set('rubric', options.rubric)
  for (const key of ['geographic_scope', 'department_code', 'country_code', 'continent', 'published_from', 'published_to'] as const) if (options[key]) query.set(key, options[key])
  const result = await apiGet<PublicPublicationPage>(`/publications/search?${query}`)
  if (!result) throw new Error('Public publication search unexpectedly returned no result')
  return result
}

export async function getPublication(language: Language, slug: string): Promise<Publication | null> {
  return apiGet<Publication>(`/publications/${language}/${encodeURIComponent(slug)}`)
}

export async function getComments(id: string, language: Language, parentId?: string): Promise<PublicComment[]> {
  const parent = parentId ? `&parent_id=${encodeURIComponent(parentId)}` : ''
  return (await apiGet<PublicComment[]>(`/community/publications/${encodeURIComponent(id)}/comments?language=${language}&limit=20${parent}`)) ?? []
}

export async function getLikeCount(id: string, language: Language): Promise<number> {
  const response = await apiGet<{ count: number }>(`/community/publications/${encodeURIComponent(id)}/likes?language=${language}`)
  return response?.count ?? 0
}
