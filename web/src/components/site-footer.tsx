import Link from 'next/link'
import Image from 'next/image'

import type { Language } from '@/lib/locale'

export function SiteFooter({ language }: { language: Language }) {
  return (
    <footer className="site-footer">
      <Link href={`/${language}`} aria-label="SouPlas"><Image src="/brand/souplas-wordmark-red.png" alt="SouPlas" width={1945} height={809} unoptimized /></Link>
      <span>{language === 'en' ? 'French · Kreyòl · English' : 'Français · Kreyòl · English'}</span>
    </footer>
  )
}
