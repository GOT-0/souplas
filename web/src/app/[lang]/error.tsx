'use client'

import { useParams } from 'next/navigation'

import { copy, isLanguage } from '@/lib/locale'

export default function ErrorPage({ reset }: { error: Error; reset: () => void }) {
  const params = useParams<{ lang?: string }>()
  const rawLang = params.lang ?? ''
  const lang = isLanguage(rawLang) ? rawLang : 'fr'
  const labels = copy[lang]
  return (
    <main className="page-shell empty-state" role="alert">
      <h1>{labels.unavailable}</h1>
      <p>{labels.unavailableDescription}</p>
      <button className="text-link retry-button" onClick={() => reset()}>{labels.retry} →</button>
    </main>
  )
}
