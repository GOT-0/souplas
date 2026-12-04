'use server'

import { redirect } from 'next/navigation'
import { actionApi, api, ApiError, clearSession, errorMessage, writeSession, type Me, type SessionTokens } from '@/lib/private-api'
import { safeArticleReturn } from '@/lib/article-return'
import { isLanguage, type Language } from '@/lib/locale'
import { canEnter } from '@/lib/workspace'

function field(data: FormData, name: string): string { return String(data.get(name) ?? '').trim() }
function raw(data: FormData, name: string): string { return String(data.get(name) ?? '') }
function fail(path: string, error: unknown): never { redirect(`${path}${path.includes('?') ? '&' : '?'}erreur=${encodeURIComponent(errorMessage(error))}`) }
function accountPath(path: string, next: string | null): string { return next ? `${path}?next=${encodeURIComponent(next)}` : path }
type MailResult = { email_configured: boolean }

export async function register(data: FormData) {
  const next = safeArticleReturn(field(data, 'next'))
  const path = accountPath('/compte/inscription', next)
  if (raw(data, 'password') !== raw(data, 'confirm_password')) redirect(`${path}${next ? '&' : '?'}erreur=${encodeURIComponent('Les mots de passe ne correspondent pas.')}`)
  try {
    await api<MailResult>('/auth/register', { method: 'POST', body: JSON.stringify({ email: field(data, 'email'), password: raw(data, 'password'), confirm_password: raw(data, 'confirm_password'), display_name: field(data, 'display_name'), return_to: next }) })
  } catch (error) { fail(path, error) }
  redirect(`${accountPath('/compte/connexion', next)}${next ? '&' : '?'}inscription=1`)
}

export async function login(data: FormData) {
  const returnTo = safeArticleReturn(field(data, 'next'))
  let tokens: SessionTokens
  let me: Me
  try {
    tokens = await api<SessionTokens>('/auth/login', { method: 'POST', body: JSON.stringify({ email: field(data, 'email'), password: raw(data, 'password') }) })
    me = await api<Me>('/auth/me', {}, tokens.access_token)
    await writeSession(tokens)
  } catch (error) {
    const path = returnTo ? `/compte/connexion?next=${encodeURIComponent(returnTo)}` : '/compte/connexion'
    fail(path, error)
  }
  redirect(canEnter(me) ? '/redaction' : returnTo ?? '/compte/commentaires')
}

export async function logout(languageOrData?: Language | FormData) {
  const language = typeof languageOrData === 'string' && isLanguage(languageOrData) ? languageOrData : 'fr'
  try { await actionApi('/auth/logout', { method: 'POST' }) } catch { /* Clear the browser session regardless. */ }
  await clearSession()
  redirect(`/${language}`)
}

function accountLanguage(data: FormData): Language {
  const value = field(data, 'language')
  return isLanguage(value) ? value : 'fr'
}

function accountDestination(page: 'profil' | 'parametres', language: Language, key: string, value: string): string {
  const query = new URLSearchParams({ lang: language, [key]: value })
  return `/compte/${page}?${query}`
}

function accountError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 400 && error.detail === 'Mot de passe actuel incorrect.') return 'password'
    if (error.status === 409) return 'conflict'
    if (error.status === 413) return 'size'
    if (error.status === 422) return 'invalid'
    if (error.status === 401) return 'session'
  }
  return 'unavailable'
}

async function accountAction(page: 'profil' | 'parametres', data: FormData, success: string, operation: () => Promise<unknown>) {
  const language = accountLanguage(data)
  try { await operation() }
  catch (error) { redirect(accountDestination(page, language, 'error', accountError(error))) }
  redirect(accountDestination(page, language, 'notice', success))
}

export async function updateProfile(data: FormData) {
  await accountAction('profil', data, 'profile', () => actionApi('/auth/me', {
    method: 'PATCH', body: JSON.stringify({ display_name: field(data, 'display_name') }),
  }))
}

export async function uploadAvatar(data: FormData) {
  await accountAction('profil', data, 'avatar', async () => {
    const file = data.get('avatar')
    if (!file || typeof file === 'string' || file.size === 0 || file.size > 5_000_000) {
      throw new ApiError(file && typeof file !== 'string' && file.size > 5_000_000 ? 413 : 422)
    }
    const body = new FormData()
    body.set('file', file)
    await actionApi('/auth/avatar', { method: 'POST', body })
  })
}

export async function updatePreferences(data: FormData) {
  const language = accountLanguage(data)
  const preferred = field(data, 'preferred_language')
  try {
    await actionApi('/auth/preferences', {
      method: 'PATCH', body: JSON.stringify({
        preferred_language: preferred,
        notification_email_enabled: data.get('notification_email_enabled') === 'on',
      }),
    })
  } catch (error) { redirect(accountDestination('parametres', language, 'error', accountError(error))) }
  redirect(accountDestination('parametres', isLanguage(preferred) ? preferred : language, 'notice', 'preferences'))
}

export async function changePassword(data: FormData) {
  await accountAction('parametres', data, 'password', async () => {
    if (raw(data, 'password') !== raw(data, 'confirm_password')) throw new ApiError(422)
    await actionApi('/auth/change-password', { method: 'POST', body: JSON.stringify({
      current_password: raw(data, 'current_password'), password: raw(data, 'password'),
      confirm_password: raw(data, 'confirm_password'),
    }) })
  })
}

export async function changeEmail(data: FormData) {
  const language = accountLanguage(data)
  let result: { email_configured: boolean }
  try {
    result = await actionApi<{ email_configured: boolean }>('/auth/change-email', {
      method: 'POST', body: JSON.stringify({
        email: field(data, 'email'), current_password: raw(data, 'current_password'),
      }),
    })
  } catch (error) { redirect(accountDestination('parametres', language, 'error', accountError(error))) }
  redirect(accountDestination('parametres', language, 'notice', result.email_configured ? 'email' : 'email_smtp'))
}

export async function subscribeAccount(data: FormData) {
  await accountAction('parametres', data, 'newsletter', () => actionApi('/newsletter/account', { method: 'POST' }))
}

export async function unsubscribeAccount(data: FormData) {
  await accountAction('parametres', data, 'newsletter_off', () => actionApi('/newsletter/account', { method: 'DELETE' }))
}

export async function requestDeletion(data: FormData) {
  await accountAction('parametres', data, 'deletion', () => actionApi('/auth/deletion-request', {
    method: 'POST', body: JSON.stringify({
      current_password: raw(data, 'current_password'), confirmation: field(data, 'confirmation'),
    }),
  }))
}

export async function confirmEmailChange(data: FormData) {
  try { await api('/auth/confirm-email-change', { method: 'POST', body: JSON.stringify({ token: field(data, 'token') }) }) }
  catch (error) { fail('/compte/changement-email', error) }
  await clearSession()
  redirect('/compte/connexion?email_change=1')
}

export async function verify(data: FormData) {
  const next = safeArticleReturn(field(data, 'next'))
  try { await api('/auth/verify-email', { method: 'POST', body: JSON.stringify({ token: field(data, 'token') }) }) }
  catch (error) { fail(accountPath('/compte/verification', next), error) }
  redirect(`/compte/connexion?verification=1${next ? `&next=${encodeURIComponent(next)}` : ''}`)
}

export async function resend(data: FormData) {
  const next = safeArticleReturn(field(data, 'next'))
  let result: MailResult
  try { result = await api<MailResult>('/auth/resend-verification', { method: 'POST', body: JSON.stringify({ email: field(data, 'email') }) }) }
  catch (error) { fail(accountPath('/compte/verification', next), error) }
  redirect(`${accountPath('/compte/verification', next)}${next ? '&' : '?'}${result.email_configured ? 'envoye=1' : 'smtp=0'}`)
}

export async function forgot(data: FormData) {
  let result: MailResult
  try { result = await api<MailResult>('/auth/forgot-password', { method: 'POST', body: JSON.stringify({ email: field(data, 'email') }) }) }
  catch (error) { fail('/compte/mot-de-passe', error) }
  redirect(`/compte/mot-de-passe?${result.email_configured ? 'envoye=1' : 'smtp=0'}`)
}

export async function reset(data: FormData) {
  if (raw(data, 'password') !== raw(data, 'confirm_password')) redirect('/compte/reinitialisation?erreur=Les%20mots%20de%20passe%20ne%20correspondent%20pas.')
  try { await api('/auth/reset-password', { method: 'POST', body: JSON.stringify({ token: field(data, 'token'), password: raw(data, 'password'), confirm_password: raw(data, 'confirm_password') }) }) }
  catch (error) { fail('/compte/reinitialisation', error) }
  redirect('/compte/connexion?reinitialise=1')
}
