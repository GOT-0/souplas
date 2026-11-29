'use client'

import { useState } from 'react'
import { setInteractionLike } from '@/app/[lang]/articles/[slug]/actions'
import type { Language } from '@/lib/locale'

export function ArticleLike({ language, publicationId, initialCount, initialLiked }: {
  language: Language; publicationId: string; initialCount: number; initialLiked: boolean
}) {
  const [count, setCount] = useState(initialCount)
  const [liked, setLiked] = useState(initialLiked)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(false)
  return <div className="article-actions__likes">
    <button type="button" aria-pressed={liked} disabled={busy} className={liked ? 'like-button like-button--active' : 'like-button'} onClick={async () => {
      setBusy(true)
      const result = await setInteractionLike(language, publicationId, !liked)
      setBusy(false)
      if (!result.ok) { setError(true); return }
      setError(false)
      setCount(value => value + (result.value ? 1 : -1))
      setLiked(result.value)
    }}>{liked ? (language === 'ht' ? 'Ou renmen' : language === 'en' ? 'Liked' : 'J’aime déjà') : (language === 'ht' ? 'M renmen' : language === 'en' ? 'Like' : 'J’aime')}</button>
    <span aria-live="polite">{count}</span>
    {error ? <p role="alert">{language === 'en' ? 'Please try again.' : language === 'ht' ? 'Eseye ankò.' : 'Veuillez réessayer.'}</p> : null}
  </div>
}
