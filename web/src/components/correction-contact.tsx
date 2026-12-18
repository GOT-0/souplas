import { contactCopy, correctionEmail } from '@/lib/contact-copy'
import type { Language } from '@/lib/locale'

export function CorrectionContact({ language }: { language: Language }) {
  return <p>{contactCopy[language].correctionEmail}{' '}
    <a className="text-link" href={`mailto:${correctionEmail}`}>{correctionEmail}</a>.
  </p>
}
