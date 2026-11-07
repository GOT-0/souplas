'use client'

import Link from 'next/link'
import { useParams } from 'next/navigation'

import { copy, isLanguage } from '@/lib/locale'

export default function NotFound() {
  const params = useParams<{ lang?: string }>()
  const rawLang = params.lang ?? ''
  const lang = isLanguage(rawLang) ? rawLang : 'fr'
  const labels = copy[lang]
  return (
    <main className="page-shell empty-state">
      <h1>{labels.notFound}</h1>
      <p>{labels.notFoundDescription}</p>
      <Link className="text-link" href={`/${lang}`}>{labels.back} →</Link>
    </main>
  )
}
