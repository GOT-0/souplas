'use client'

import Image from 'next/image'
import { useEffect, useRef } from 'react'

import type { PublicAdvertisement } from '@/lib/advertising'
import { useAdvertisementMeasure } from './analytics-tracker'

const mediaUrl = /^\/api\/v1\/media\/[0-9a-f-]+\/content$/i

export function AdvertisementCard({ advertisement, apiOrigin }: { advertisement: PublicAdvertisement; apiOrigin: string }) {
  const card = useRef<HTMLElement>(null)
  const measure = useAdvertisementMeasure(apiOrigin, advertisement.id, advertisement.language, advertisement.version)
  const impression = useRef(measure.impression)
  impression.current = measure.impression
  useEffect(() => {
    const element = card.current
    if (!element || !('IntersectionObserver' in window)) return
    const observer = new IntersectionObserver(entries => {
      if (!entries.some(entry => entry.isIntersecting)) return
      observer.disconnect()
      void impression.current()
    }, { threshold: 0.5 })
    observer.observe(element)
    return () => observer.disconnect()
  }, [])
  const image = advertisement.image && mediaUrl.test(advertisement.image.url) ? advertisement.image : null
  return <article ref={card} className="advertisement-card" aria-label={`${advertisement.label} : ${advertisement.headline}`}>
    {image ? <div className="advertisement-card__image"><Image src={image.url} alt={image.alt_text} width={image.width} height={image.height} sizes="(max-width: 700px) 100vw, 420px" unoptimized /></div> : null}
    <div className="advertisement-card__body"><span className="advertisement-card__label">{advertisement.label}</span><strong>{advertisement.headline}</strong>{advertisement.description ? <p>{advertisement.description}</p> : null}<span className="advertisement-card__sponsor">{advertisement.advertiser_name}</span><a href={advertisement.destination_url} target="_blank" rel="noopener noreferrer sponsored" onClick={() => { void measure.click() }}>Voir l’annonce ↗</a>{image?.credit ? <small>Image : {image.credit}</small> : null}</div>
  </article>
}

export function AdvertisementPlacement({ advertisements, title, apiOrigin }: { advertisements: PublicAdvertisement[]; title: string; apiOrigin: string }) {
  return advertisements.length ? <section className="advertisement-placement" aria-label={title}><div className="section-heading"><h2>{title}</h2><span /></div><div className="advertisement-grid">{advertisements.map(advertisement => <AdvertisementCard key={advertisement.id} advertisement={advertisement} apiOrigin={apiOrigin} />)}</div></section> : null
}
