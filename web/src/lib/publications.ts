import 'server-only'

import type { Language } from './locale'

export type PublicationSummary = {
  id: string
  language: Language
  slug: string
  title: string
  excerpt: string
  published_at: string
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

export type Publication = PublicationSummary & { body: string; media: PublicMedia[] }

export type PublicComment = {
  id: string
  author_display_name: string
  body: string
  created_at: string
}

const apiOrigin = (process.env.SOUPLAS_API_URL ?? 'http://127.0.0.1:8000').replace(/\/$/, '')

async function apiGet<T>(path: string): Promise<T | null> {
  const response = await fetch(`${apiOrigin}/api/v1${path}`, { cache: 'no-store' })
  if (response.status === 404) return null
  if (!response.ok) throw new Error(`Public API returned ${response.status}`)
  return (await response.json()) as T
}

export async function listPublications(language: Language, offset: number): Promise<PublicationSummary[]> {
  return (await apiGet<PublicationSummary[]>(`/publications?language=${language}&limit=11&offset=${offset}`)) ?? []
}

export async function getPublication(language: Language, slug: string): Promise<Publication | null> {
  return apiGet<Publication>(`/publications/${language}/${encodeURIComponent(slug)}`)
}

export async function getComments(id: string, language: Language): Promise<PublicComment[]> {
  return (await apiGet<PublicComment[]>(`/community/publications/${encodeURIComponent(id)}/comments?language=${language}&limit=20`)) ?? []
}
