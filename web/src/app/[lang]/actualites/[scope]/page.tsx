import { notFound } from 'next/navigation'
import { PublicationListing } from '@/components/publication-listing'
import { isLanguage } from '@/lib/locale'
import { type GeographicScope } from '@/lib/taxonomy'

const scopes: GeographicScope[] = ['regional', 'national', 'international']
const labels = {
  fr: { regional: 'Actualité régionale', national: 'Actualité nationale', international: 'Actualité internationale' },
  ht: { regional: 'Nouvèl rejyonal', national: 'Nouvèl nasyonal', international: 'Nouvèl entènasyonal' },
  en: { regional: 'Regional news', national: 'National news', international: 'International news' },
}

export default async function NewsByScopePage({ params, searchParams }: { params: Promise<{ lang: string; scope: string }>; searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const { lang, scope } = await params
  if (!isLanguage(lang) || !scopes.includes(scope as GeographicScope)) notFound()
  const query = await searchParams
  return <PublicationListing rawFilters={query} language={lang} title={labels[lang][scope as GeographicScope]} intro={lang === 'en' ? 'Explore published articles in this area.' : lang === 'ht' ? 'Dekouvri atik ki pibliye nan zòn sa a.' : 'Explorez les articles publiés dans ce périmètre.'} geographicScope={scope as GeographicScope} path={`/${lang}/actualites/${scope}`} />
}
