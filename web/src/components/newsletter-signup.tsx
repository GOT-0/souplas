import type { Language } from '@/lib/locale'
import { subscribeToNewsletter } from '@/app/[lang]/newsletter-actions'

const copy: Record<Language, { title: string; description: string; email: string; consent: string; submit: string; submitted: string; invalid: string; unavailable: string; demoNotice: string }> = {
  fr: {
    title: 'La newsletter SouPlas',
    description: 'Recevez nos nouvelles dans votre boîte mail. Votre demande sera enregistrée en attente; la confirmation par email sera mise en place plus tard.',
    email: 'Votre adresse email',
    consent: 'J’accepte de recevoir la newsletter SouPlas et je peux me désabonner à tout moment.',
    submit: 'M’inscrire',
    submitted: 'Merci. Votre demande est enregistrée en attente. La confirmation et l’activation par email seront mises en place plus tard.',
    invalid: 'Saisissez une adresse email et confirmez votre accord.',
    unavailable: 'Le service est momentanément indisponible. Réessayez plus tard.',
    demoNotice: 'Formulaire désactivé dans cet aperçu fictif.',
  },
  ht: {
    title: 'Bilten SouPlas la',
    description: 'Resevwa nouvèl nou yo nan bwat imel ou. Demann ou an ap anrejistre an atant; n ap mete konfimasyon pa imel la annapre.',
    email: 'Adrès imel ou',
    consent: 'Mwen dakò resevwa bilten SouPlas la. Mwen ka dezabòne nenpòt lè.',
    submit: 'Enskri mwen',
    submitted: 'Mèsi. Nou anrejistre demann ou an an atant. N ap mete konfimasyon ak aktivasyon pa imel la annapre.',
    invalid: 'Antre yon adrès imel epi konfime konsantman ou.',
    unavailable: 'Sèvis la pa disponib pou kounye a. Eseye ankò pita.',
    demoNotice: 'Fòm sa a dezaktive nan aperçu fiktif la.',
  },
  en: {
    title: 'The SouPlas newsletter',
    description: 'Get our news in your inbox. Your request will be saved as pending; email confirmation will be added later.',
    email: 'Your email address',
    consent: 'I agree to receive the SouPlas newsletter and can unsubscribe at any time.',
    submit: 'Subscribe',
    submitted: 'Thank you. Your request has been saved as pending. Email confirmation and activation will be added later.',
    invalid: 'Enter an email address and confirm your consent.',
    unavailable: 'The service is temporarily unavailable. Please try again later.',
    demoNotice: 'This form is disabled in the fictional preview.',
  },
}

export function NewsletterSignup({ language, status, demo = false }: { language: Language; status?: string | string[]; demo?: boolean }) {
  const labels = copy[language]
  const action = subscribeToNewsletter.bind(null, language)
  const message = status === 'submitted' ? labels.submitted : status === 'invalid' ? labels.invalid : status === 'unavailable' ? labels.unavailable : null
  const isError = status === 'invalid' || status === 'unavailable'

  return (
    <section className="newsletter" id="newsletter" aria-labelledby="newsletter-heading">
      <div>
        <p className="eyebrow">SouPlas</p>
        <h2 id="newsletter-heading">{labels.title}</h2>
        <p>{labels.description}</p>
      </div>
      <form action={action} className="newsletter-form" aria-disabled={demo}>
        <fieldset disabled={demo} className="newsletter-fields">
          <label htmlFor="newsletter-email">{labels.email}</label>
          <input id="newsletter-email" name="email" type="email" autoComplete="email" maxLength={254} required />
          <label className="newsletter-consent">
            <input type="checkbox" name="consent" required />
            <span>{labels.consent}</span>
          </label>
          <button type="submit">{labels.submit}</button>
        </fieldset>
        {demo ? <p className="newsletter-message">{labels.demoNotice}</p> : null}
        {message ? <p className={isError ? 'newsletter-message newsletter-message--error' : 'newsletter-message'} role={isError ? 'alert' : 'status'}>{message}</p> : null}
      </form>
    </section>
  )
}
