import type { Metadata } from 'next'
import { notFound } from 'next/navigation'

import { PublicationListing } from '@/components/publication-listing'
import { isLanguage } from '@/lib/locale'
import { isEditorialRubric, taxonomyLabel } from '@/lib/taxonomy'

export const dynamic = 'force-dynamic'

type Props = {
  params: Promise<{ lang: string; rubric: string }>
  searchParams: Promise<{ q?: string | string[]; page?: string | string[] }>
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
  const rawPage = Array.isArray(filters.page) ? filters.page[0] : filters.page
  const rawQuery = Array.isArray(filters.q) ? filters.q[0] : filters.q
  const parsedPage = Number(rawPage ?? 1)
  const page = Number.isSafeInteger(parsedPage) && parsedPage >= 1 ? parsedPage : 1
  const query = (rawQuery ?? '').trim().slice(0, 120)

  return (
    <PublicationListing
      language={lang}
      title={taxonomyLabel(lang, rubric)}
      intro={intros[lang]}
      query={query}
      page={page}
      rubric={rubric}
      path={`/${lang}/rubriques/${rubric}`}
    />
  )
}
