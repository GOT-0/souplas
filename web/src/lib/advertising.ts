import 'server-only'

import type { Language } from './locale'

export type PublicAdvertisement = {
  id: string
  version: number
  advertiser_name: string
  label: string
  headline: string
  description: string
  destination_url: string
  language: Language
  placement: 'homepage' | 'article' | 'sidebar'
  image: { media_id: string; url: string; alt_text: string; credit: string; license: string; width: number; height: number; content_type: string } | null
}

export function publicApiOrigin(): string {
  return (process.env.SOUPLAS_PUBLIC_API_URL ?? process.env.SOUPLAS_API_URL ?? 'http://127.0.0.1:8000').replace(/\/$/, '')
}

export async function getPlacements(placement: PublicAdvertisement['placement'], language: Language, limit = 3): Promise<PublicAdvertisement[]> {
  const origin = (process.env.SOUPLAS_API_URL ?? 'http://127.0.0.1:8000').replace(/\/$/, '')
  try {
    const response = await fetch(`${origin}/api/v1/advertising/placements/${placement}?language=${language}&limit=${limit}`, { cache: 'no-store' })
    if (!response.ok) return []
    return await response.json() as PublicAdvertisement[]
  } catch { return [] }
}
