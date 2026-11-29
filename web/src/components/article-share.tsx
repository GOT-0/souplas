'use client'

import { useEffect, useState } from 'react'

import type { Language } from '@/lib/locale'

const labels = {
  fr: { title: 'Partager', facebook: 'Facebook', whatsapp: 'WhatsApp', x: 'X', copy: 'Copier le lien', copied: 'Lien copié', failed: 'Impossible de copier le lien.' },
  ht: { title: 'Pataje', facebook: 'Facebook', whatsapp: 'WhatsApp', x: 'X', copy: 'Kopye lyen an', copied: 'Lyen an kopye', failed: 'Nou pa ka kopye lyen an.' },
  en: { title: 'Share', facebook: 'Facebook', whatsapp: 'WhatsApp', x: 'X', copy: 'Copy link', copied: 'Link copied', failed: 'Could not copy the link.' },
} as const

export function ArticleShare({ language, slug }: { language: Language; slug: string }) {
  const [status, setStatus] = useState('')
  const [url, setUrl] = useState('')
  const path = `/${language}/articles/${encodeURIComponent(slug)}`
  useEffect(() => { setUrl(new URL(path, window.location.origin).toString()) }, [path])
  const encoded = encodeURIComponent(url)
  const text = labels[language]

  async function copyLink() {
    try { await navigator.clipboard.writeText(url); setStatus(text.copied) }
    catch { setStatus(text.failed) }
  }

  return <div className="article-share" aria-label={text.title}>
    <span>{text.title}</span>
    {url ? <>
      <a href={`https://www.facebook.com/sharer/sharer.php?u=${encoded}`} target="_blank" rel="noopener noreferrer">{text.facebook}</a>
      <a href={`https://wa.me/?text=${encoded}`} target="_blank" rel="noopener noreferrer">{text.whatsapp}</a>
      <a href={`https://twitter.com/intent/tweet?url=${encoded}`} target="_blank" rel="noopener noreferrer">{text.x}</a>
      <button type="button" onClick={copyLink}>{text.copy}</button>
    </> : null}
    {status ? <span role="status" className="article-share__status">{status}</span> : null}
  </div>
}
