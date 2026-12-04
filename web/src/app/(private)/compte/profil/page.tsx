import Link from 'next/link'
import { PendingButton } from '@/components/pending-button'
import { accountCopy, accountMessage } from '@/lib/account-copy'
import { accountHref, accountLanguage } from '@/lib/account-language'
import { canEnter, requireMe } from '@/lib/workspace'
import { updateProfile, uploadAvatar } from '../actions'

export default async function ProfilePage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const [me, params] = await Promise.all([requireMe(), searchParams])
  const language = accountLanguage(params.lang, me.preferred_language)
  const t = accountCopy[language]
  const studio = canEnter(me)
  const created = me.created_at ? new Intl.DateTimeFormat(language === 'ht' ? 'fr-HT' : language, { dateStyle: 'long' }).format(new Date(me.created_at)) : '—'
  const notice = accountMessage(language, 'notice', params.notice)
  const error = accountMessage(language, 'error', params.error)
  return <main className="account-overview" lang={language}>
    <nav className="account-overview__breadcrumb" aria-label="Breadcrumb"><Link href={`/${language}`}>{t.home}</Link><span aria-hidden="true">/</span><span>{t.profile}</span></nav>
    <header className="account-overview__heading"><div><p className="eyebrow">{t.account}</p><h1>{t.profile}</h1><p>{t.profileDescription}</p></div><Link href={accountHref('parametres', language)}>{t.backSettings} <span aria-hidden="true">→</span></Link></header>
    {notice ? <p className="form-notice" role="status">{notice}</p> : null}
    {error ? <p className="form-notice form-notice--error" role="alert">{error}</p> : null}
    <div className="account-overview__grid">
      <section className="account-overview__card account-overview__identity" aria-labelledby="profile-identity">
        <div className="account-overview__avatar" aria-hidden="true">{me.avatar_url ? <img src={me.avatar_url} alt="" /> : me.display_name.trim().charAt(0).toLocaleUpperCase(language)}</div>
        <div><h2 id="profile-identity">{me.display_name}</h2><p>{me.email}</p><span className="account-overview__status">{me.email_verified ? t.verified : t.unverified}</span></div>
      </section>
      <section className="account-overview__card" aria-labelledby="profile-details"><h2 id="profile-details">{t.details}</h2><dl className="account-overview__facts"><div><dt>{t.name}</dt><dd>{me.display_name}</dd></div><div><dt>{t.email}</dt><dd>{me.email}</dd></div><div><dt>{t.memberSince}</dt><dd>{created}</dd></div><div><dt>{t.access}</dt><dd>{studio ? t.studioAccess : t.readerAccess}</dd></div></dl></section>
      <section className="account-overview__card" aria-labelledby="profile-edit"><h2 id="profile-edit">{t.name}</h2><form action={updateProfile} className="stack-form account-form"><input type="hidden" name="language" value={language} /><label>{t.name}<input name="display_name" defaultValue={me.display_name} minLength={1} maxLength={100} autoComplete="name" required /></label><PendingButton label={t.saveName} pendingLabel={t.saving} /></form></section>
      <section className="account-overview__card" aria-labelledby="profile-photo"><h2 id="profile-photo">{t.photo}</h2><form action={uploadAvatar} className="stack-form account-form"><input type="hidden" name="language" value={language} /><label>{t.photo}<input name="avatar" type="file" accept="image/jpeg,image/png,image/webp" required /><small>{t.photoHelp}</small></label><PendingButton label={t.savePhoto} pendingLabel={t.uploading} /></form></section>
    </div>
    <section className="account-overview__links" aria-label="Quick access"><Link href="/compte/commentaires"><strong>{t.comments}</strong><span>{t.commentsDescription}</span><b aria-hidden="true">↗</b></Link>{studio ? <Link href="/redaction"><strong>{t.studio}</strong><span>{t.studioDescription}</span><b aria-hidden="true">↗</b></Link> : null}</section>
  </main>
}
