import type { Metadata } from 'next'
import { notFound } from 'next/navigation'

import { ThemeListing } from '@/components/theme-listing'
import { isLanguage } from '@/lib/locale'
import { isTheme, taxonomyLabel, themeSections } from '@/lib/taxonomy'

export const dynamic = 'force-dynamic'

type Props = { params: Promise<{ lang: string; theme: string; section: string }>; searchParams: Promise<{ page?: string }> }

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { lang, theme, section } = await params
  return isLanguage(lang) && isTheme(theme) && themeSections[theme].includes(section) ? { title: `${taxonomyLabel(lang, section)} · ${taxonomyLabel(lang, theme)}` } : {}
}

export default async function SectionPage({ params, searchParams }: Props) {
  const { lang, theme, section } = await params
  if (!isLanguage(lang) || !isTheme(theme) || !themeSections[theme].includes(section)) notFound()
  const rawPage = (await searchParams).page
  const page = Number(rawPage ?? 1)
  return <ThemeListing language={lang} theme={theme} section={section} page={Number.isSafeInteger(page) && page >= 1 && page <= 10000 ? page : 1} />
}
