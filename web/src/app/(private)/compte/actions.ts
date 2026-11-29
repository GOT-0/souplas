'use server'

import { redirect } from 'next/navigation'
import { actionApi, api, clearSession, errorMessage, writeSession, type Me, type SessionTokens } from '@/lib/private-api'
import { safeArticleReturn } from '@/lib/article-return'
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

export async function logout() {
  try { await actionApi('/auth/logout', { method: 'POST' }) } catch { /* Clear the browser session regardless. */ }
  await clearSession()
  redirect('/compte/connexion')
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
