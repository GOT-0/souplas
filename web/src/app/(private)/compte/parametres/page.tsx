import Link from 'next/link'
import { PendingButton } from '@/components/pending-button'
import { accountCopy, accountMessage } from '@/lib/account-copy'
import { accountHref, accountLanguage } from '@/lib/account-language'
import { protectedApi } from '@/lib/private-api'
import { requireMe } from '@/lib/workspace'
import { changeEmail, changePassword, requestDeletion, subscribeAccount, unsubscribeAccount, updatePreferences } from '../actions'

type NewsletterStatus = { status: 'pending' | 'active' | 'unsubscribed' | null; language: string | null }

export default async function AccountSettingsPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const [me, params, newsletter] = await Promise.all([
    requireMe(), searchParams, protectedApi<NewsletterStatus>('/newsletter/account'),
  ])
  const language = accountLanguage(params.lang, me.preferred_language)
  const t = accountCopy[language]
  const notice = accountMessage(language, 'notice', params.notice)
  const error = accountMessage(language, 'error', params.error)
  const newsletterLabel = newsletter.status === 'active' ? t.newsletterActive : newsletter.status === 'pending' ? t.newsletterPending : newsletter.status === 'unsubscribed' ? t.newsletterOff : t.newsletterNone
  return <main className="account-overview" lang={language}>
    <nav className="account-overview__breadcrumb" aria-label="Breadcrumb"><Link href={accountHref('profil', language)}>{t.profile}</Link><span aria-hidden="true">/</span><span>{t.settings}</span></nav>
    <header className="account-overview__heading"><div><p className="eyebrow">{t.account}</p><h1>{t.settings}</h1><p>{t.settingsDescription}</p></div><Link href={accountHref('profil', language)}>{t.backProfile} <span aria-hidden="true">→</span></Link></header>
    {notice ? <p className="form-notice" role="status">{notice}</p> : null}
    {error ? <p className="form-notice form-notice--error" role="alert">{error}</p> : null}
    <div className="account-overview__grid">
      <section className="account-overview__card" aria-labelledby="settings-email"><h2 id="settings-email">{t.email}</h2><p className="account-overview__value">{me.email}</p><span className="account-overview__status">{me.email_verified ? t.verified : t.unverified}</span><form action={changeEmail} className="stack-form account-form"><input type="hidden" name="language" value={language} /><label>{t.newEmail}<input name="email" type="email" autoComplete="email" maxLength={254} required /></label><label>{t.currentPassword}<input name="current_password" type="password" autoComplete="current-password" required /></label><p className="account-form__help">{t.emailHelp}</p><PendingButton label={t.requestEmail} pendingLabel={t.loading} /></form></section>
      <section className="account-overview__card" aria-labelledby="settings-security"><h2 id="settings-security">{t.security}</h2><form action={changePassword} className="stack-form account-form"><input type="hidden" name="language" value={language} /><label>{t.currentPassword}<input name="current_password" type="password" autoComplete="current-password" required /></label><label>{t.newPassword}<input name="password" type="password" autoComplete="new-password" minLength={12} maxLength={128} required /></label><label>{t.confirmPassword}<input name="confirm_password" type="password" autoComplete="new-password" minLength={12} maxLength={128} required /></label><p className="account-form__help">{t.passwordHelp}</p><PendingButton label={t.changePassword} pendingLabel={t.loading} /></form></section>
      <section className="account-overview__card" aria-labelledby="settings-preferences"><h2 id="settings-preferences">{t.preferences}</h2><form action={updatePreferences} className="stack-form account-form"><input type="hidden" name="language" value={language} /><label>{t.language}<select name="preferred_language" defaultValue={me.preferred_language ?? 'fr'}><option value="fr">Français</option><option value="ht">Kreyòl ayisyen</option><option value="en">English</option></select></label><label className="checkbox-label"><input type="checkbox" name="notification_email_enabled" defaultChecked={me.notification_email_enabled ?? true} />{t.notifications}</label><p className="account-form__help">{t.notificationHelp}</p><PendingButton label={t.savePreferences} pendingLabel={t.saving} /></form></section>
      <section className="account-overview__card" aria-labelledby="settings-newsletter"><h2 id="settings-newsletter">{t.newsletter}</h2><p className="account-overview__value">{newsletterLabel}</p><p>{t.newsletterHelp}</p>{newsletter.status === 'active' ? <form action={unsubscribeAccount} className="account-form"><input type="hidden" name="language" value={language} /><PendingButton label={t.unsubscribe} pendingLabel={t.loading} className="secondary-button" /></form> : <form action={subscribeAccount} className="account-form"><input type="hidden" name="language" value={language} /><PendingButton label={t.subscribe} pendingLabel={t.loading} /></form>}</section>
      <section className="account-overview__card account-overview__card--wide" aria-labelledby="settings-deletion"><h2 id="settings-deletion">{t.deletion}</h2><p>{t.deletionHelp}</p>{me.deletion_requested_at ? <p className="account-overview__status">{t.deletionPending}</p> : <form action={requestDeletion} className="stack-form account-form"><input type="hidden" name="language" value={language} /><label>{t.currentPassword}<input name="current_password" type="password" autoComplete="current-password" required /></label><label>{t.confirmation}<input name="confirmation" type="text" pattern="SUPPRIMER" autoComplete="off" required /></label><PendingButton label={t.requestDeletion} pendingLabel={t.loading} className="secondary-button" /></form>}</section>
    </div>
  </main>
}
