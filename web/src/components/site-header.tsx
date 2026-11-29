import Link from 'next/link'
import Image from 'next/image'

import type { Language } from '@/lib/locale'
import { ApiError, protectedApi, readSession, type Me } from '@/lib/private-api'
import { canEnter } from '@/lib/workspace'
import { SiteNavigation } from './site-navigation'

export async function SiteHeader({ language }: { language: Language }) {
  let me: Me | null = null
  if (await readSession()) {
    try { me = await protectedApi<Me>('/auth/me') }
    catch (error) { if (!(error instanceof ApiError && error.status === 401)) throw error }
  }
  return (
    <header className="site-header">
      <div className="site-topline"><div className="site-topline__inner"><span>{language === 'ht' ? 'Nouvèl ki pi pre ou' : language === 'en' ? 'The news close to you' : 'L’actualité au plus près de vous'}</span><Link href={`/${language}#newsletter`}>{language === 'ht' ? 'Bilten nouvèl' : language === 'en' ? 'Newsletter' : 'La newsletter'} <span aria-hidden="true">↗</span></Link></div></div>
      <div className="site-header__inner">
        <Link className="wordmark" href={`/${language}`} aria-label="SouPlas">
          <Image src="/brand/souplas-wordmark-red.png" alt="SouPlas" width={1945} height={809} priority unoptimized />
        </Link>
        <SiteNavigation language={language} me={me} canAccessStudio={me ? canEnter(me) : false} />
      </div>
    </header>
  )
}
