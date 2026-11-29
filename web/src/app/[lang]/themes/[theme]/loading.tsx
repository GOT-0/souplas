'use client'

import { useParams } from 'next/navigation'

import { isLanguage } from '@/lib/locale'

export default function ThemeLoading() {
  const params = useParams<{ lang?: string }>()
  const lang = isLanguage(params.lang ?? '') ? params.lang : 'fr'
  const message = lang === 'ht' ? 'N ap chaje atik yo…' : lang === 'en' ? 'Loading articles…' : 'Chargement des articles…'
  return <main className="theme-page theme-page__loading" role="status"><p>{message}</p></main>
}
