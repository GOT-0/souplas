'use server'

import { redirect } from 'next/navigation'
import { actionApi, api, clearSession, errorMessage, writeSession, type SessionTokens } from '@/lib/private-api'
import { safeArticleReturn } from '@/lib/article-return'

function field(data: FormData, name: string): string { return String(data.get(name) ?? '').trim() }
function raw(data: FormData, name: string): string { return String(data.get(name) ?? '') }
function fail(path: string, error: unknown): never { redirect(`${path}${path.includes('?') ? '&' : '?'}erreur=${encodeURIComponent(errorMessage(error))}`) }

export async function register(data: FormData) {
  try {
    await api('/auth/register', { method: 'POST', body: JSON.stringify({ email: field(data, 'email'), password: raw(data, 'password'), display_name: field(data, 'display_name') }) })
  } catch (error) { fail('/compte/inscription', error) }
  redirect('/compte/attente')
}

export async function login(data: FormData) {
  const returnTo = safeArticleReturn(field(data, 'next'))
  let tokens: SessionTokens
  try {
    tokens = await api<SessionTokens>('/auth/login', { method: 'POST', body: JSON.stringify({ email: field(data, 'email'), password: raw(data, 'password'), mfa_code: field(data, 'mfa_code') || null }) })
    await writeSession(tokens)
  } catch (error) {
    const path = returnTo ? `/compte/connexion?next=${encodeURIComponent(returnTo)}` : '/compte/connexion'
    fail(path, error)
  }
  redirect(tokens.mfa_required ? '/compte/mfa' : returnTo ?? '/redaction')
}

export async function logout() {
  try { await actionApi('/auth/logout', { method: 'POST' }) } catch { /* Clear the browser session regardless. */ }
  await clearSession()
  redirect('/compte/connexion')
}

export async function verify(data: FormData) {
  try { await api('/auth/verify-email', { method: 'POST', body: JSON.stringify({ token: field(data, 'token') }) }) }
  catch (error) { fail('/compte/verification', error) }
  redirect('/compte/connexion?verification=1')
}

export async function resend(data: FormData) {
  try { await api('/auth/resend-verification', { method: 'POST', body: JSON.stringify({ email: field(data, 'email') }) }) }
  catch (error) { fail('/compte/verification', error) }
  redirect('/compte/verification?envoye=1')
}

export async function forgot(data: FormData) {
  try { await api('/auth/forgot-password', { method: 'POST', body: JSON.stringify({ email: field(data, 'email') }) }) }
  catch (error) { fail('/compte/mot-de-passe', error) }
  redirect('/compte/mot-de-passe?envoye=1')
}

export async function reset(data: FormData) {
  try { await api('/auth/reset-password', { method: 'POST', body: JSON.stringify({ token: field(data, 'token'), password: raw(data, 'password') }) }) }
  catch (error) { fail('/compte/reinitialisation', error) }
  redirect('/compte/connexion?reinitialise=1')
}

export type MFAState = { error: string; uri?: string; recovery?: string[] }
export async function setupMfa(_previous: MFAState, data: FormData): Promise<MFAState> {
  try {
    const result = await actionApi<{ provisioning_uri: string }>('/auth/mfa/setup', { method: 'POST', body: JSON.stringify({ password: raw(data, 'password') }) })
    return { error: '', uri: result.provisioning_uri }
  } catch (error) { return { error: errorMessage(error) } }
}

export async function confirmMfa(_previous: MFAState, data: FormData): Promise<MFAState> {
  try {
    const result = await actionApi<{ recovery_codes: string[] }>('/auth/mfa/confirm', { method: 'POST', body: JSON.stringify({ code: field(data, 'code') }) })
    return { error: '', recovery: result.recovery_codes }
  } catch (error) { return { error: errorMessage(error) } }
}
