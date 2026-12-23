import type { Metadata } from 'next'
import { notFound } from 'next/navigation'

import { PublicationListing } from '@/components/publication-listing'
import { isLanguage } from '@/lib/locale'
import { isEditorialRubric, taxonomyLabel } from '@/lib/taxonomy'

export const dynamic = 'force-dynamic'

type Props = {
  params: Promise<{ lang: string; rubric: string }>
  searchParams: Promise<Record<string, string | string[] | undefined>>
}

const intros = {
  fr: 'Les articles publiés dans cette rubrique.',
  ht: 'Atik ki pibliye nan rubrik sa a.',
  en: 'Published articles in this section.',
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { lang, rubric } = await params
  return isLanguage(lang) && isEditorialRubric(rubric)
    ? { title: taxonomyLabel(lang, rubric) }
    : {}
}

export default async function RubricPage({ params, searchParams }: Props) {
  const { lang, rubric } = await params
  if (!isLanguage(lang) || !isEditorialRubric(rubric)) notFound()
  const filters = await searchParams

  return (
    <PublicationListing
      rawFilters={filters}
      language={lang}
      title={taxonomyLabel(lang, rubric)}
      intro={intros[lang]}
      rubric={rubric}
      path={`/${lang}/rubriques/${rubric}`}
    />
  )
}
