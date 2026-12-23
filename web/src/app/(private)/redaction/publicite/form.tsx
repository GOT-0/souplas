'use client'

import { useState } from 'react'
import type { Advertisement, Media } from '@/lib/private-api'

type Props = { campaign?: Advertisement; media: Media[] }
function parts(value?: string): { date: string; offset: string } {
  if (!value) return { date: '', offset: '-05:00' }
  const offset = value.match(/(Z|[+-]\d{2}:\d{2})$/)?.[1] ?? 'Z'
  return { date: value.slice(0, 16), offset: offset === 'Z' ? '+00:00' : offset }
}
function haitiOffset(value: string, current: string): string {
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(value)) return current
  const formatter = new Intl.DateTimeFormat('en-US', { timeZone: 'America/Port-au-Prince', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
  const matching = ['-04:00', '-05:00'].filter(offset => {
    const instant = new Date(`${value}:00${offset}`)
    if (Number.isNaN(instant.getTime())) return false
    const parts = Object.fromEntries(formatter.formatToParts(instant).map(part => [part.type, part.value]))
    return `${parts.year}-${parts.month}-${parts.day}T${parts.hour}:${parts.minute}` === value
  })
  return matching.includes(current) ? current : matching[0] ?? current
}
function ScheduleField({ name, title, value }: { name: string; title: string; value?: string }) {
  const initial = parts(value)
  const [offset, setOffset] = useState(initial.offset)
  return <div className="ad-schedule"><label>{title}<input type="datetime-local" name={name} defaultValue={initial.date} onChange={event => setOffset(current => haitiOffset(event.target.value, current))} required /></label><label>Fuseau<select name={`${name}_offset`} value={offset} onChange={event => setOffset(event.target.value)}><option value="-05:00">Haïti UTC−05</option><option value="-04:00">Haïti UTC−04</option><option value="+00:00">UTC</option></select></label></div>
}

export function AdvertisementForm({ campaign, media }: Props) {
  const [selectedMedia, setSelectedMedia] = useState(campaign?.media_id ?? '')
  return <>
    <label>Annonceur<input name="advertiser_name" defaultValue={campaign?.advertiser_name} maxLength={200} required /></label>
    <label>Titre de l’annonce<input name="headline" defaultValue={campaign?.headline} maxLength={200} required /></label>
    <label>Description<textarea name="description" defaultValue={campaign?.description} rows={3} maxLength={2000} /></label>
    <label>Destination HTTPS<input name="destination_url" type="url" defaultValue={campaign?.destination_url} placeholder="https://exemple.org" aria-describedby="ad-destination-help" required /><small id="ad-destination-help">Adresse HTTPS sans paramètres « ? », fragment « # » ni identifiants.</small></label>
    <div className="ad-form-grid"><label>Langue<select name="language" defaultValue={campaign?.language ?? 'fr'}><option value="fr">Français</option><option value="ht">Kreyòl</option><option value="en">English</option></select></label>
      <label>Emplacement<select name="placement" defaultValue={campaign?.placement ?? 'homepage'}><option value="homepage">Accueil</option><option value="article">Article</option><option value="sidebar">Colonne latérale</option></select></label>
      <label>Priorité<input name="priority" type="number" min={0} max={100} defaultValue={campaign?.priority ?? 0} required /></label></div>
    <ScheduleField name="starts_at" title="Début" value={campaign?.starts_at} />
    <ScheduleField name="ends_at" title="Fin" value={campaign?.ends_at} />
    <p className="admin-meta">Choisissez le décalage horaire correspondant à chaque date. Le calendrier de l’annonce est vérifié par l’API.</p>
    <label>Image de la bibliothèque<select name="media_id" value={selectedMedia} onChange={event => setSelectedMedia(event.target.value)}><option value="">Aucune image</option>{campaign?.media_id && !media.some(item => item.id === campaign.media_id) ? <option value={campaign.media_id}>Image actuelle</option> : null}{media.filter(item => item.status === 'active').map(item => <option value={item.id} key={item.id}>{item.title}</option>)}</select></label>
    <label>Texte alternatif de l’image<input name="alt_text" defaultValue={campaign?.alt_text ?? ''} maxLength={1000} disabled={!selectedMedia} required={Boolean(selectedMedia)} /><small>Obligatoire si une image est choisie.</small></label>
  </>
}
