import Link from 'next/link'

import type { Language } from '@/lib/locale'

export function SiteFooter({ language }: { language: Language }) {
  return (
    <footer className="site-footer">
      <Link href={`/${language}`}>SouPlas</Link>
      <span>{language === 'en' ? 'French · Kreyòl · English' : 'Français · Kreyòl · English'}</span>
    </footer>
  )
}
