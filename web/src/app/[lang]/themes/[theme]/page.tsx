import type { Metadata } from 'next'
import { notFound } from 'next/navigation'

import { ThemeListing } from '@/components/theme-listing'
import { isLanguage } from '@/lib/locale'
import { isTheme, taxonomyLabel } from '@/lib/taxonomy'

export const dynamic = 'force-dynamic'

type Props = { params: Promise<{ lang: string; theme: string }>; searchParams: Promise<{ page?: string }> }

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { lang, theme } = await params
  return isLanguage(lang) && isTheme(theme) ? { title: taxonomyLabel(lang, theme) } : {}
}

export default async function ThemePage({ params, searchParams }: Props) {
  const { lang, theme } = await params
  if (!isLanguage(lang) || !isTheme(theme)) notFound()
  const rawPage = (await searchParams).page
  const page = Number(rawPage ?? 1)
  return <ThemeListing language={lang} theme={theme} page={Number.isSafeInteger(page) && page >= 1 && page <= 10000 ? page : 1} />
}
