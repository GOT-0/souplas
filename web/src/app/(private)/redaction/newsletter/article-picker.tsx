'use client'

import { useEffect, useState } from 'react'

type Language = 'fr' | 'ht' | 'en'
type Article = { id: string; slug: string; title: string }
type Selected = { id: string; title: string }

export function ArticlePicker({ initialLanguage = 'fr', initialSelected = [] }: { initialLanguage?: Language; initialSelected?: Selected[] }) {
  const [language, setLanguage] = useState<Language>(initialLanguage)
  const [selected, setSelected] = useState<Selected[]>(initialSelected)
  const [offset, setOffset] = useState(0)
  const [articles, setArticles] = useState<Article[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    setLoading(true)
    setError(false)
    fetch(`/api/publications?language=${language}&offset=${offset}`, { signal: controller.signal, cache: 'no-store' })
      .then(async response => {
        if (!response.ok) throw new Error('Publications indisponibles')
        return await response.json() as Article[]
      })
      .then(rows => { setArticles(rows); setLoading(false) })
      .catch(reason => { if (reason instanceof Error && reason.name === 'AbortError') return; setArticles([]); setError(true); setLoading(false) })
    return () => controller.abort()
  }, [language, offset])

  function choose(article: Article, checked: boolean) {
    setSelected(current => checked
      ? current.some(item => item.id === article.id) || current.length >= 20 ? current : [...current, { id: article.id, title: article.title }]
      : current.filter(item => item.id !== article.id))
  }

  return <div className="newsletter-picker">
    <label>Langue de la campagne<select name="language" value={language} onChange={event => { setLanguage(event.target.value as Language); setSelected([]); setOffset(0) }}><option value="fr">Français</option><option value="ht">Kreyòl</option><option value="en">English</option></select></label>
    <fieldset><legend>Articles publiés ({selected.length}/20 sélectionnés)</legend>
      {selected.map(article => <input key={article.id} type="hidden" name="publication_ids" value={article.id} />)}
      {selected.length ? <ul className="newsletter-selected">{selected.map(article => <li key={article.id}>{article.title}<button type="button" className="text-button" onClick={() => setSelected(current => current.filter(item => item.id !== article.id))} aria-label={`Retirer ${article.title}`}>Retirer</button></li>)}</ul> : <p className="admin-meta">Choisissez au moins un article. Seules les versions actuellement publiées sont acceptées.</p>}
      {loading ? <p role="status">Chargement des articles…</p> : error ? <p role="alert">Les articles ne sont pas disponibles. Réessayez en changeant de page.</p> : articles.length ? <ul className="newsletter-article-list">{articles.map(article => <li key={article.id}><label><input type="checkbox" checked={selected.some(item => item.id === article.id)} disabled={selected.length >= 20 && !selected.some(item => item.id === article.id)} onChange={event => choose(article, event.target.checked)} /><span>{article.title}</span></label></li>)}</ul> : <p className="admin-meta">Aucun article publié sur cette page.</p>}
      <div className="reader-pagination"><button type="button" className="text-button" disabled={loading || offset === 0} onClick={() => setOffset(current => Math.max(0, current - 20))}>← Précédent</button>{articles.length === 20 ? <button type="button" className="text-button" disabled={loading} onClick={() => setOffset(current => current + 20)}>Suivant →</button> : null}</div>
    </fieldset>
  </div>
}
