import type { Metadata } from 'next'
import { notFound } from 'next/navigation'

import { SiteFooter } from '@/components/site-footer'
import { SiteHeader } from '@/components/site-header'
import { isLanguage } from '@/lib/locale'
import '../globals.css'
import '../institutional.css'
import '../magazine.css'
import '../refonte.css'

export const metadata: Metadata = {
  title: { default: 'SouPlas', template: '%s | SouPlas' },
  description: 'Publications de SouPlas.',
}

export default async function PublicLayout({
  children,
  params,
}: Readonly<{
  children: React.ReactNode
  params: Promise<{ lang: string }>
}>) {
  const { lang } = await params
  if (!isLanguage(lang)) notFound()

  return (
    <html lang={lang}>
      <body>
        <SiteHeader language={lang} />
        {children}
        <SiteFooter language={lang} />
      </body>
    </html>
  )
}
