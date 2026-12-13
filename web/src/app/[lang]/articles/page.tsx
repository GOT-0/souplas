import type { Metadata } from 'next'
import { notFound } from 'next/navigation'

import { PublicationListing } from '@/components/publication-listing'
import { isLanguage } from '@/lib/locale'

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

  return (
    <PublicationListing
      rawFilters={filters}
      language={lang}
      title={pageTitles[lang].title}
      intro={pageTitles[lang].intro}
    />
  )
}
