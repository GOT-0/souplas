import type { Metadata } from 'next'
import Link from 'next/link'
import { notFound } from 'next/navigation'
import { PageViewTracker } from '@/components/analytics-tracker'
import { publicApiOrigin } from '@/lib/advertising'
import { randomUUID } from 'node:crypto'
import { ContactForm } from '@/components/contact-form'
import { CorrectionContact } from '@/components/correction-contact'
import { contactCopy } from '@/lib/contact-copy'
import { getPublication } from '@/lib/publications'

import { isLanguage, type Language } from '@/lib/locale'
import { institutionalIntros, institutionalLabels, institutionalSections, institutionalSlugs, isInstitutionalSlug, type InstitutionalSlug } from '@/lib/institutional'

type Params = { params: Promise<{ lang: string; page: string }>; searchParams: Promise<{ article?: string }> }

const languageNote: Record<Language, string> = {
  fr: '',
  ht: 'Tèks dokiman sa a disponib an franse pou kounye a.',
  en: 'This document is currently available in French.',
}

export async function generateMetadata({ params }: Params): Promise<Metadata> {
  const { lang, page } = await params
  if (!isLanguage(lang) || !isInstitutionalSlug(page)) return {}
  return { title: institutionalLabels[lang][page], description: page === 'contact' ? contactCopy[lang].intro : institutionalIntros[page] }
}

export function generateStaticParams() {
  return (['fr', 'ht', 'en'] as const).flatMap(lang => institutionalSlugs.map(page => ({ lang, page })))
}

function RelatedLinks({ language, current }: { language: Language; current: InstitutionalSlug }) {
  return (
    <nav className="institutional-nav" aria-label={language === 'fr' ? 'Pages institutionnelles' : language === 'ht' ? 'Paj enstitisyonèl' : 'Institutional pages'}>
      {institutionalSlugs.map(slug => <Link key={slug} href={`/${language}/informations/${slug}`} aria-current={slug === current ? 'page' : undefined}>{institutionalLabels[language][slug]}<span aria-hidden="true">↗</span></Link>)}
    </nav>
  )
}

export default async function InstitutionalPage({ params, searchParams }: Params) {
  const { lang, page } = await params
  if (!isLanguage(lang) || !isInstitutionalSlug(page)) notFound()

  const isAbout = page === 'a-propos'
  const isContact = page === 'contact'
  const isPrivacy = page === 'confidentialite'
  const articleSlug = isContact ? (await searchParams).article : undefined
  let article: { id: string; title: string; slug: string } | undefined
  if (typeof articleSlug === 'string' && /^[a-z0-9]+(-[a-z0-9]+)*$/.test(articleSlug) && articleSlug.length <= 160) {
    try {
      const publication = await getPublication(lang, articleSlug)
      if (publication) article = { id: publication.id, title: publication.title, slug: publication.slug }
    } catch { /* General contact remains available. */ }
  }

  return (
    <main className="institutional-page">
      <PageViewTracker pageType="institutional" pageKey={page} language={lang} apiOrigin={publicApiOrigin()} />
      <div className="institutional-page__heading">
        <p className="institutional-page__eyebrow">SouPlas <span aria-hidden="true">/</span> {lang === 'fr' ? 'Informations' : lang === 'ht' ? 'Enfòmasyon' : 'Information'}</p>
        <h1>{institutionalLabels[lang][page]}</h1>
        <p>{isContact ? contactCopy[lang].intro : institutionalIntros[page]}</p>
        {isPrivacy ? <p className="institutional-page__updated" lang="fr">Dernière modification : <time dateTime="2026-12-15">15 décembre 2026</time></p> : null}
      </div>
      <div className="institutional-page__layout">
        <div className="institutional-page__content" lang={isContact ? lang : 'fr'}>
          {isContact && <><CorrectionContact language={lang} />{articleSlug && !article && <p role="note">{contactCopy[lang].missing}</p>}<ContactForm language={lang} requestId={randomUUID()} article={article} /></>}
          {!isContact && languageNote[lang] ? <p className="institutional-page__language-note" lang={lang}>{languageNote[lang]} <Link href={`/fr/informations/${page}`}>Français ↗</Link></p> : null}
          {(!isContact ? institutionalSections[page] : []).map(section => (
            <section key={section.heading} className="institutional-section">
              <h2>{section.heading}</h2>
              {section.paragraphs.map(paragraph => <p key={paragraph}>{paragraph}</p>)}
              {isAbout && section.heading === 'Notre approche' ? <Link className="institutional-inline-link" href={`/${lang}#newsletter`}>Newsletter ↗</Link> : null}
              {isContact && section.heading === 'Nous suivre' ? <Link className="institutional-inline-link" href={`/${lang}#newsletter`}>Newsletter ↗</Link> : null}
              {isPrivacy && section.heading === 'Conservation, sécurité et droits' ? <Link className="institutional-inline-link" href={`/${lang}/informations/contact`}>Contact ↗</Link> : null}
              {page === 'mentions-legales' && section.heading === 'Données personnelles et droit applicable' ? <Link className="institutional-inline-link" href={`/${lang}/informations/confidentialite`}>Politique de confidentialité ↗</Link> : null}
            </section>
          ))}
          {page === 'mentions-legales' || isPrivacy ? <div className="institutional-page__pending" role="note"><strong>Informations à compléter</strong><p>L’adresse administrative et les renseignements d’hébergement seront ajoutés après confirmation.</p></div> : null}
          {isAbout ? <Link className="institutional-page__cta" href={`/${lang}/informations/contact`}>Contacter la rédaction <span aria-hidden="true">→</span></Link> : null}
        </div>
        <aside className="institutional-page__aside">
          <p>{lang === 'fr' ? 'À découvrir' : lang === 'ht' ? 'Pou dekouvri' : 'Explore'}</p>
          <RelatedLinks language={lang} current={page} />
        </aside>
      </div>
    </main>
  )
}
