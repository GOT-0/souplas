import type { Language } from '@/lib/locale'
import { subscribeToNewsletter } from '@/app/[lang]/newsletter-actions'

const copy: Record<Language, { title: string; description: string; email: string; consent: string; submit: string; submitted: string; invalid: string; unavailable: string }> = {
  fr: {
    title: 'La newsletter SouPlas',
    description: 'Recevez nos nouvelles dans votre boîte mail après confirmation de votre adresse par email.',
    email: 'Votre adresse email',
    consent: 'J’accepte de recevoir la newsletter SouPlas et je peux me désabonner à tout moment.',
    submit: 'M’inscrire',
    submitted: 'Merci. Si nécessaire, un email vous permettra de confirmer votre abonnement. Vérifiez aussi les courriers indésirables.',
    invalid: 'Saisissez une adresse email et confirmez votre accord.',
    unavailable: 'Le service est momentanément indisponible. Réessayez plus tard.',
  },
  ht: {
    title: 'Bilten SouPlas la',
    description: 'Resevwa nouvèl nou yo nan bwat imel ou apre ou fin konfime adrès ou pa imel.',
    email: 'Adrès imel ou',
    consent: 'Mwen dakò resevwa bilten SouPlas la. Mwen ka dezabòne nenpòt lè.',
    submit: 'Enskri mwen',
    submitted: 'Mèsi. Si sa nesesè, yon imel ap pèmèt ou konfime abònman ou. Tcheke dosye spam ou tou.',
    invalid: 'Antre yon adrès imel epi konfime konsantman ou.',
    unavailable: 'Sèvis la pa disponib pou kounye a. Eseye ankò pita.',
  },
  en: {
    title: 'The SouPlas newsletter',
    description: 'Get our news in your inbox after confirming your email address.',
    email: 'Your email address',
    consent: 'I agree to receive the SouPlas newsletter and can unsubscribe at any time.',
    submit: 'Subscribe',
    submitted: 'Thank you. If needed, an email will let you confirm your subscription. Please also check your spam folder.',
    invalid: 'Enter an email address and confirm your consent.',
    unavailable: 'The service is temporarily unavailable. Please try again later.',
  },
}

export function NewsletterSignup({ language, status }: { language: Language; status?: string | string[] }) {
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
      <form action={action} className="newsletter-form">
        <fieldset className="newsletter-fields">
          <label htmlFor="newsletter-email">{labels.email}</label>
          <input id="newsletter-email" name="email" type="email" autoComplete="email" maxLength={254} required />
          <label className="newsletter-consent">
            <input type="checkbox" name="consent" required />
            <span>{labels.consent}</span>
          </label>
          <button type="submit">{labels.submit}</button>
        </fieldset>
        {message ? <p className={isError ? 'newsletter-message newsletter-message--error' : 'newsletter-message'} role={isError ? 'alert' : 'status'}>{message}</p> : null}
      </form>
    </section>
  )
}
