'use server'

import { redirect } from 'next/navigation'

import { actionApi, errorMessage, type Advertisement } from '@/lib/private-api'

const base = '/redaction/publicite'
const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
const localDate = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/
const offsets = ['+00:00', '-04:00', '-05:00']
function value(data: FormData, name: string): string { return String(data.get(name) ?? '').trim() }
function invalid(target: string): never { redirect(`${target}?erreur=${encodeURIComponent('Vérifiez les champs et réessayez.')}`) }
function failed(target: string, error: unknown): never { redirect(`${target}?erreur=${encodeURIComponent(errorMessage(error))}`) }
function identity(data: FormData): { id: string; version: number; target: string } {
  const id = value(data, 'id')
  const version = Number(data.get('version'))
  if (!uuid.test(id) || !Number.isSafeInteger(version) || version < 1) invalid(base)
  return { id, version, target: `${base}/${id}` }
}
function schedule(data: FormData, name: string, target: string): string {
  const date = value(data, name)
  const offset = value(data, `${name}_offset`)
  if (!localDate.test(date) || !offsets.includes(offset)) invalid(target)
  const result = `${date}:00${offset}`
  if (Number.isNaN(Date.parse(result))) invalid(target)
  return result
}
function content(data: FormData, target: string) {
  const advertiser_name = value(data, 'advertiser_name')
  const headline = value(data, 'headline')
  const description = value(data, 'description')
  const destination_url = value(data, 'destination_url')
  const language = value(data, 'language')
  const placement = value(data, 'placement')
  const priority = Number(data.get('priority'))
  const media_id = value(data, 'media_id')
  const alt_text = value(data, 'alt_text')
  const starts_at = schedule(data, 'starts_at', target)
  const ends_at = schedule(data, 'ends_at', target)
  let destination: URL
  try { destination = new URL(destination_url) } catch { invalid(target) }
  if (!advertiser_name || advertiser_name.length > 200 || !headline || headline.length > 200 || description.length > 2000 || destination.protocol !== 'https:' || destination.username || destination.password || destination.search || destination.hash || !['fr', 'ht', 'en'].includes(language) || !['homepage', 'article', 'sidebar'].includes(placement) || !Number.isInteger(priority) || priority < 0 || priority > 100 || (media_id !== '' && !uuid.test(media_id)) || Boolean(media_id) !== Boolean(alt_text) || alt_text.length > 1000 || Date.parse(ends_at) <= Date.parse(starts_at)) invalid(target)
  return { advertiser_name, headline, description, destination_url, language, placement, priority, media_id: media_id || null, alt_text: alt_text || null, starts_at, ends_at }
}

export async function createAdvertisement(data: FormData): Promise<never> {
  const payload = content(data, base)
  let campaign: Advertisement
  try { campaign = await actionApi<Advertisement>('/advertising/campaigns', { method: 'POST', body: JSON.stringify(payload) }) }
  catch (error) { failed(base, error) }
  redirect(`${base}/${campaign.id}?succes=1`)
}

export async function updateAdvertisement(data: FormData): Promise<never> {
  const { id, version, target } = identity(data)
  const payload = content(data, target)
  try { await actionApi(`/advertising/campaigns/${id}`, { method: 'PUT', body: JSON.stringify({ ...payload, expected_version: version }) }) }
  catch (error) { failed(target, error) }
  redirect(`${target}?succes=1`)
}

export async function transitionAdvertisement(data: FormData): Promise<never> {
  const { id, version, target } = identity(data)
  const operation = value(data, 'operation')
  const reason = value(data, 'reason')
  if (!['activate', 'pause', 'archive'].includes(operation) || !reason || reason.length > 2000) invalid(target)
  try { await actionApi(`/advertising/campaigns/${id}/${operation}`, { method: 'POST', body: JSON.stringify({ expected_version: version, reason }) }) }
  catch (error) { failed(target, error) }
  redirect(`${target}?succes=1`)
}
