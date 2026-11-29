'use server'

import { redirect } from 'next/navigation'

import { actionApi, errorMessage, type NewsletterCampaign } from '@/lib/private-api'

const base = '/redaction/newsletter'
const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
function text(data: FormData, name: string): string { return String(data.get(name) ?? '').trim() }
function failure(target: string, error: unknown): never { redirect(`${target}?erreur=${encodeURIComponent(errorMessage(error))}`) }
function invalid(target: string): never { redirect(`${target}?erreur=${encodeURIComponent('Vérifiez les champs et réessayez.')}`) }
function identity(data: FormData): { id: string; version: number; target: string } {
  const id = text(data, 'id')
  const version = Number(data.get('version'))
  if (!uuid.test(id) || !Number.isSafeInteger(version) || version < 1) invalid(base)
  return { id, version, target: `${base}/${id}` }
}
function content(data: FormData, target: string) {
  const language = text(data, 'language')
  const subject = text(data, 'subject')
  const introduction = text(data, 'introduction')
  const publicationIds = data.getAll('publication_ids').map(String)
  if (!['fr', 'ht', 'en'].includes(language) || !subject || subject.length > 200 || /[\r\n]/.test(subject) || !introduction || introduction.length > 5000 || publicationIds.length < 1 || publicationIds.length > 20 || publicationIds.some(id => !uuid.test(id)) || new Set(publicationIds).size !== publicationIds.length) invalid(target)
  return { language, subject, introduction, publication_ids: publicationIds }
}

export async function createCampaign(data: FormData): Promise<never> {
  const payload = content(data, base)
  let campaign: NewsletterCampaign
  try { campaign = await actionApi<NewsletterCampaign>('/newsletter/campaigns', { method: 'POST', body: JSON.stringify(payload) }) }
  catch (error) { failure(base, error) }
  redirect(`${base}/${campaign.id}?succes=1`)
}

export async function updateCampaign(data: FormData): Promise<never> {
  const { id, version, target } = identity(data)
  const payload = content(data, target)
  try { await actionApi(`/newsletter/campaigns/${id}`, { method: 'PUT', body: JSON.stringify({ ...payload, expected_version: version }) }) }
  catch (error) { failure(target, error) }
  redirect(`${target}?succes=1`)
}

export async function queueCampaign(data: FormData): Promise<never> {
  const { id, version, target } = identity(data)
  try { await actionApi(`/newsletter/campaigns/${id}/queue`, { method: 'POST', body: JSON.stringify({ expected_version: version }) }) }
  catch (error) { failure(target, error) }
  redirect(`${target}?succes=1`)
}

export async function cancelCampaign(data: FormData): Promise<never> {
  const { id, version, target } = identity(data)
  const reason = text(data, 'reason')
  if (!reason || reason.length > 2000) invalid(target)
  try { await actionApi(`/newsletter/campaigns/${id}/cancel`, { method: 'POST', body: JSON.stringify({ expected_version: version, reason }) }) }
  catch (error) { failure(target, error) }
  redirect(`${target}?succes=1`)
}
