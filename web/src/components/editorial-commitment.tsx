import Link from 'next/link'
import { contactCopy } from '@/lib/contact-copy'
import type { Language } from '@/lib/locale'
import { CorrectionContact } from './correction-contact'

export function EditorialCommitment({ language, slug }: { language: Language; slug: string }) {
  const text = contactCopy[language]
  return <section className="editorial-commitment" aria-labelledby="editorial-commitment-title">
    <h2 id="editorial-commitment-title">{text.commitment}</h2><p>{text.commitmentText}</p>
    <CorrectionContact language={language} />
    <Link href={`/${language}/informations/contact?article=${encodeURIComponent(slug)}`} className="text-link">{text.contact} →</Link>
  </section>
}
