'use client'

import { useState } from 'react'
import { rubrics, taxonomyLabel } from '@/lib/taxonomy'

type Country = { code: string; name: string; continent: string }
type Department = { code: string; name: string }
const topicOptions = [...rubrics, 'initiatives-citoyennes'] as const
type Props = { scope?: string | null; category?: string | null; selectedTopics?: string[]; countryCode?: string | null; departmentCode?: string | null; locality?: string | null; legacyCategory?: string | null; needsReview?: boolean; countries: Country[]; departments: Department[] }

export function TaxonomyFieldsClient({ scope: initialScope, category, selectedTopics = [], countryCode, departmentCode, locality, legacyCategory, needsReview, countries, departments }: Props) {
  const [scope, setScope] = useState(initialScope ?? '')
  const [country, setCountry] = useState(countryCode && countryCode !== 'HT' ? countryCode : '')
  const [department, setDepartment] = useState(departmentCode ?? '')
  const [place, setPlace] = useState(locality ?? '')
  const [countrySearch, setCountrySearch] = useState('')
  const countryNames = new Intl.DisplayNames(['fr'], { type: 'region' })
  const visibleCountries = countries.filter(item => item.code === country || `${countryNames.of(item.code)} ${item.name} ${item.code}`.toLocaleLowerCase().includes(countrySearch.toLocaleLowerCase()))
  return <>
    {needsReview ? <p className="form-notice form-notice--error">Ce classement ancien doit être complété avant une nouvelle soumission. Choisissez un département et une rubrique actuelle.{legacyCategory ? ` Ancienne rubrique : ${taxonomyLabel('fr', legacyCategory)}.` : ''}</p> : null}
    <label>Périmètre géographique<select name="geographic_scope" value={scope} onChange={event => { setScope(event.target.value); setCountry(''); setDepartment(''); setPlace(''); setCountrySearch('') }} required><option value="">Choisir</option><option value="regional">Régional</option><option value="national">National</option><option value="international">International</option></select></label>
    {scope === 'regional' ? <><label>Département d’Haïti<select name="department_code" value={department} onChange={event => setDepartment(event.target.value)} required><option value="">Choisir un département</option>{departments.map(item => <option value={item.code} key={item.code}>{item.name}</option>)}</select></label><label>Commune (facultatif)<input name="locality" value={place} onChange={event => setPlace(event.target.value)} maxLength={120} /></label></> : null}
    {scope === 'international' ? <><label>Rechercher un pays<input type="search" value={countrySearch} onChange={event => setCountrySearch(event.target.value)} placeholder="Nom ou code ISO" aria-label="Rechercher un pays" /></label><label>Pays<select name="country_code" value={country} onChange={event => setCountry(event.target.value)} required><option value="">Choisir un pays</option>{visibleCountries.filter(item => item.code !== 'HT' || item.code === country).map(item => <option value={item.code} key={item.code}>{countryNames.of(item.code) ?? item.name} ({item.code})</option>)}</select></label><label>Ville (facultatif)<input name="locality" value={place} onChange={event => setPlace(event.target.value)} maxLength={120} /></label></> : null}
    {scope === 'national' ? <p className="fine-print">Pays associé automatiquement : Haïti.</p> : null}
    <label>Rubrique principale<select name="category" defaultValue={category && rubrics.includes(category as typeof rubrics[number]) ? category : ''} required><option value="">Choisir une rubrique</option>{rubrics.map(code => <option key={code} value={code}>{taxonomyLabel('fr', code)}</option>)}</select></label>
    <fieldset className="taxonomy-fieldset"><legend>Sujets associés (facultatif)</legend><div>{topicOptions.map(code => <label key={code}><input type="checkbox" name="topics" value={code} defaultChecked={selectedTopics.includes(code)} /> {taxonomyLabel('fr', code)}</label>)}</div></fieldset>
  </>
}
