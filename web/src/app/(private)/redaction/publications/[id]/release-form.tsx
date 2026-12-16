'use client'

import Link from 'next/link'
import { useState } from 'react'
import { useFormStatus } from 'react-dom'
import { taxonomyLabel } from '@/lib/taxonomy'
import type { ReleasePlan } from '@/lib/release'
import { workspaceAction } from '../../actions'

function PublishButton({ disabled }: { disabled: boolean }) {
  const { pending } = useFormStatus()
  return <button className="primary-button" disabled={disabled || pending}>{pending ? 'Publication en cours…' : 'Publier la sélection →'}</button>
}

export function ReleaseForm({ plan }: { plan: ReleasePlan }) {
  const original = plan.languages.find(item => item.language === plan.original_language && item.can_publish)
  const [selected, setSelected] = useState<string[]>(original ? [original.language] : [])
  const [confirmed, setConfirmed] = useState(false)
  const ready = selected.length > 0 && selected.every(language => plan.languages.some(item => item.language === language && item.can_publish)) && (!plan.original_required || selected.includes(plan.original_language))
  function toggle(language: string) {
    setSelected(previous => previous.includes(language) ? previous.filter(item => item !== language) : [...previous, language])
    setConfirmed(false)
  }
  return <section id="release-panel" className="workspace-panel release-panel" aria-labelledby="release-heading">
    <h2 id="release-heading">Mise en ligne</h2>
    <p>Choisissez les langues et relisez les versions approuvées ci-dessous. La publication de la sélection sera effectuée en une seule opération.</p>
    {plan.original_required && <p className="form-notice">La langue originale doit être publiée lors de cette première mise en ligne ou de la republication de l’article archivé.</p>}
    {plan.published_languages.length > 0 && <div className="release-current"><h3>Versions déjà en ligne</h3><ul>{plan.published_languages.map(item => <li key={item.language}>{item.language.toUpperCase()} · version {item.published_version} · {item.title}</li>)}</ul><p>Les langues qui ne sont pas sélectionnées conserveront leur version publique actuelle.</p></div>}
    {plan.languages.length ? <form action={workspaceAction} className="stack-form">
      <input type="hidden" name="kind" value="publication-publish" /><input type="hidden" name="id" value={plan.publication_id} /><input type="hidden" name="version" value={plan.expected_version} />
      {plan.languages.map(item => <div className="release-language" key={item.language} data-release-language={item.language}>
        <h3>{item.language.toUpperCase()} · {item.title}</h3>
        <label className="checkbox-label"><input type="checkbox" aria-label={`Sélectionner ${item.language.toUpperCase()}`} checked={selected.includes(item.language)} disabled={!item.can_publish || plan.original_required && item.language === plan.original_language} onChange={() => toggle(item.language)} />Publier cette langue{item.language === plan.original_language ? ' · original' : ''}</label>
        {selected.includes(item.language) && <input type="hidden" name="release_selection" value={`${item.language}:${item.approved_version}`} />}
        <p>{item.excerpt}</p>
        <dl className="release-summary">
          <div><dt>Version approuvée</dt><dd>{item.approved_version}</dd></div>
          <div><dt>Signature publique</dt><dd>{item.signature || 'Non renseignée'}</dd></div>
          <div><dt>Classement</dt><dd>{[item.geographic_scope ? ({ regional: 'Régional', national: 'National', international: 'International' }[item.geographic_scope] ?? item.geographic_scope) : 'Non renseigné', item.category && taxonomyLabel('fr', item.category), item.department_code, item.country_code, item.locality].filter(Boolean).join(' · ')}</dd></div>
          {item.topics.length > 0 && <div><dt>Sujets</dt><dd>{item.topics.map(code => taxonomyLabel('fr', code)).join(', ')}</dd></div>}
          <div><dt>Médias approuvés</dt><dd>{item.media_count}</dd></div>
          <div><dt>Approbation</dt><dd><time dateTime={item.approved_at}>{new Intl.DateTimeFormat('fr', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'America/Port-au-Prince' }).format(new Date(item.approved_at))}</time></dd></div>
          {item.source_version && <div><dt>Original de référence</dt><dd>Version {item.source_version}</dd></div>}
        </dl>
        <details><summary>Sources publiques approuvées</summary><p className="long-text">{item.public_references || 'Non renseignées dans cette révision.'}</p></details>
        <p><Link href={`/redaction/publications/${plan.publication_id}/revisions/${item.approved_version}`}>Ouvrir la révision approuvée v{item.approved_version} →</Link></p>
        {item.warnings.length > 0 && <div className="form-notice" role="note"><strong>À vérifier avant publication</strong><ul>{item.warnings.map(warning => <li key={warning}>{warning}</li>)}</ul></div>}
      </div>)}
      <p className="release-selection-status" role="status">{selected.length ? `Sélection : ${selected.map(value => value.toUpperCase()).join(', ')}` : 'Sélectionnez au moins une langue approuvée.'}</p>
      <label className="checkbox-label"><input type="checkbox" name="confirmation" value="yes" required checked={confirmed} onChange={event => setConfirmed(event.target.checked)} disabled={!ready} />Je confirme la mise en ligne des langues sélectionnées et de leurs versions approuvées.</label>
      <PublishButton disabled={!ready || !confirmed} />
    </form> : <p>Aucune version approuvée disponible pour la mise en ligne.</p>}
  </section>
}
