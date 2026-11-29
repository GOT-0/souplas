import type { Metadata } from 'next'
import { notFound } from 'next/navigation'

import { PublicationListing } from '@/components/publication-listing'
import { isLanguage } from '@/lib/locale'
import { isEditorialRubric, type EditorialRubric, type GeographicScope } from '@/lib/taxonomy'

export const dynamic = 'force-dynamic'

type Props = {
  params: Promise<{ lang: string }>
  searchParams: Promise<Record<string, string | string[] | undefined>>
}

const pageTitles = {
  fr: { title: 'Articles', intro: 'Tous les articles publiés sur SouPlas.' },
  ht: { title: 'Atik', intro: 'Tout atik ki pibliye sou SouPlas.' },
  en: { title: 'Articles', intro: 'All articles published on SouPlas.' },
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { lang } = await params
  return isLanguage(lang) ? { title: pageTitles[lang].title } : {}
}

export default async function ArticlesPage({ params, searchParams }: Props) {
  const { lang } = await params
  if (!isLanguage(lang)) notFound()
  const filters = await searchParams
  const rawPage = Array.isArray(filters.page) ? filters.page[0] : filters.page
  const rawQuery = Array.isArray(filters.q) ? filters.q[0] : filters.q
  const rawRubric = Array.isArray(filters.rubric) ? filters.rubric[0] : filters.rubric
  const parsedPage = Number(rawPage ?? 1)
  const page = Number.isSafeInteger(parsedPage) && parsedPage >= 1 ? parsedPage : 1
  const query = (rawQuery ?? '').trim().slice(0, 120)
  const rubric: EditorialRubric | undefined =
    rawRubric && isEditorialRubric(rawRubric) ? rawRubric : undefined
  const one = (key: string) => Array.isArray(filters[key]) ? filters[key][0] : filters[key]
  const rawScope = one('geographic_scope')
  const geographicScope: GeographicScope | undefined = rawScope === 'regional' || rawScope === 'national' || rawScope === 'international' ? rawScope : undefined
  const departmentCode = /^HT-(AR|CE|GA|NI|ND|NE|NO|OU|SD|SE)$/.test(one('department_code') ?? '') ? one('department_code') : undefined
  const countryCode = /^[A-Z]{2}$/.test(one('country_code') ?? '') ? one('country_code') : undefined
  const continent = ['Africa', 'America', 'Antarctica', 'Asia', 'Europe', 'Oceania'].includes(one('continent') ?? '') ? one('continent') : undefined
  const publishedFrom = /^\d{4}-\d{2}-\d{2}$/.test(one('published_from') ?? '') ? one('published_from') : undefined
  const publishedTo = /^\d{4}-\d{2}-\d{2}$/.test(one('published_to') ?? '') ? one('published_to') : undefined

  return (
    <PublicationListing
      language={lang}
      title={pageTitles[lang].title}
      intro={pageTitles[lang].intro}
      query={query}
      page={page}
      rubric={rubric}
      geographicScope={geographicScope}
      departmentCode={departmentCode}
      countryCode={countryCode}
      continent={continent}
      publishedFrom={publishedFrom}
      publishedTo={publishedTo}
    />
  )
}
