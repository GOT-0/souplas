import { notFound } from 'next/navigation'
import { PublicationListing } from '@/components/publication-listing'
import { isLanguage } from '@/lib/locale'
import { isEditorialRubric, type GeographicScope } from '@/lib/taxonomy'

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
  const one = (key: string): string | undefined => { const value = query[key]; return Array.isArray(value) ? value[0] : value }
  const pageValue = Number(one('page') ?? 1)
  const page = Number.isSafeInteger(pageValue) && pageValue > 0 ? pageValue : 1
  const rawRubric = one('rubric')
  const rubric = rawRubric && isEditorialRubric(rawRubric) ? rawRubric : undefined
  const departmentCode = /^HT-(AR|CE|GA|NI|ND|NE|NO|OU|SD|SE)$/.test(one('department_code') ?? '') ? one('department_code') : undefined
  const countryCode = /^[A-Z]{2}$/.test(one('country_code') ?? '') ? one('country_code') : undefined
  const continent = ['Africa', 'America', 'Antarctica', 'Asia', 'Europe', 'Oceania'].includes(one('continent') ?? '') ? one('continent') : undefined
  const publishedFrom = /^\d{4}-\d{2}-\d{2}$/.test(one('published_from') ?? '') ? one('published_from') : undefined
  const publishedTo = /^\d{4}-\d{2}-\d{2}$/.test(one('published_to') ?? '') ? one('published_to') : undefined
  return <PublicationListing language={lang} title={labels[lang][scope as GeographicScope]} intro={lang === 'en' ? 'Explore published articles in this area.' : lang === 'ht' ? 'Dekouvri atik ki pibliye nan zòn sa a.' : 'Explorez les articles publiés dans ce périmètre.'} query={(one('q') ?? '').slice(0, 120)} page={page} rubric={rubric} geographicScope={scope as GeographicScope} path={`/${lang}/actualites/${scope}`} departmentCode={departmentCode} countryCode={countryCode} continent={continent} publishedFrom={publishedFrom} publishedTo={publishedTo} />
}
