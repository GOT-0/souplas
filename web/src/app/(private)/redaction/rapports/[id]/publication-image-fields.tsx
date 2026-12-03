'use client'

import Link from 'next/link'
import { useState } from 'react'

import type { Media } from '@/lib/private-api'

export function PublicationImageFields({ media, canUpload }: { media: Media[]; canUpload: boolean }) {
  const activeMedia = media.filter(item => item.status === 'active')
  const [selected, setSelected] = useState('')
  return <fieldset className="workspace-panel">
    <legend>Image de couverture (facultative)</legend>
    {activeMedia.length > 0 ? <>
      <label>Image<select name="media_id" value={selected} onChange={event => setSelected(event.target.value)}><option value="">Aucune image</option>{activeMedia.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}</select></label>
      <label>Texte alternatif<input name="alt_text" maxLength={1000} required={Boolean(selected)} placeholder="Décrivez l’image pour les lecteurs utilisant une aide vocale" /></label>
      <label>Légende<input name="caption" maxLength={2000} /></label>
    </> : <p>Aucune image n’est disponible dans la bibliothèque. Vous pourrez en ajouter une après la création de l’article.</p>}
    {canUpload && <p className="fine-print"><Link href="/redaction/medias">Téléverser une image dans la bibliothèque ↗</Link></p>}
  </fieldset>
}
