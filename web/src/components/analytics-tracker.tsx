'use client'

import { useEffect, useRef } from 'react'

type Language = 'fr' | 'ht' | 'en'
type Receipt = { token: string; expires_at: string }
async function receipt(origin: string, kind: 'publications' | 'advertisements', id: string, language: Language, version?: number): Promise<Receipt | null> {
  try {
    const response = await fetch(`${origin}/api/v1/analytics/${kind}/${id}/receipt`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(kind === 'advertisements' ? { language, expected_version: version } : { language }), cache: 'no-store' })
    return response.ok ? await response.json() as Receipt : null
  } catch { return null }
}

async function event(origin: string, token: string, name: 'article.view' | 'ad.impression' | 'ad.click'): Promise<boolean> {
  try {
    const response = await fetch(`${origin}/api/v1/analytics/events`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ token, event: name }), keepalive: true, cache: 'no-store' })
    return response.ok
  } catch { return false }
}

export function useAdvertisementMeasure(origin: string, id: string, language: Language, version: number) {
  const active = useRef<{ token: string; expires: number } | null>(null)
  const pending = useRef<Promise<boolean> | null>(null)
  async function impression(): Promise<boolean> {
    if (active.current && active.current.expires > Date.now()) return true
    if (pending.current) return pending.current
    const task = (async () => {
      const issued = await receipt(origin, 'advertisements', id, language, version)
      if (!issued) return false
      const recorded = await event(origin, issued.token, 'ad.impression')
      if (recorded) active.current = { token: issued.token, expires: Date.parse(issued.expires_at) }
      return recorded
    })()
    pending.current = task
    try { return await task } finally { pending.current = null }
  }
  async function click(): Promise<void> {
    if (await impression() && active.current) await event(origin, active.current.token, 'ad.click')
  }
  return { impression, click }
}

export function ArticleViewTracker({ id, language, apiOrigin }: { id: string; language: Language; apiOrigin: string }) {
  const marker = useRef<HTMLDivElement>(null)
  const started = useRef(false)
  useEffect(() => {
    const element = marker.current
    if (!element || !('IntersectionObserver' in window)) return
    const observer = new IntersectionObserver(entries => {
      if (!entries.some(entry => entry.isIntersecting) || started.current) return
      started.current = true
      observer.disconnect()
      void (async () => { const issued = await receipt(apiOrigin, 'publications', id, language); if (issued) await event(apiOrigin, issued.token, 'article.view') })()
    })
    observer.observe(element)
    return () => observer.disconnect()
  }, [apiOrigin, id, language])
  return <div ref={marker} className="analytics-observer" aria-hidden="true" />
}
