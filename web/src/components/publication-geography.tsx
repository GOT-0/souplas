'use client'

import { useState } from 'react'
import type { Language } from '@/lib/locale'
import type { GeographicScope } from '@/lib/taxonomy'
import { continents } from '@/lib/publication-filters'

const labels = {
  fr: ['Périmètre', 'Tous les périmètres', 'Régional', 'National', 'International', 'Département', 'Tous les départements', 'Continent', 'Tous les continents', 'Pays', 'Tous les pays'],
  ht: ['Zòn', 'Tout zòn', 'Rejyonal', 'Nasyonal', 'Entènasyonal', 'Depatman', 'Tout depatman', 'Kontinan', 'Tout kontinan', 'Peyi', 'Tout peyi'],
  en: ['Area', 'All areas', 'Regional', 'National', 'International', 'Department', 'All departments', 'Continent', 'All continents', 'Country', 'All countries'],
}
const continentLabels = {
  fr: ['Afrique', 'Amérique', 'Antarctique', 'Asie', 'Europe', 'Océanie'],
  ht: ['Afrik', 'Amerik', 'Antatik', 'Azi', 'Ewòp', 'Oseyani'],
  en: [...continents],
}

export function PublicationGeography({ language, fixedScope, initialScope, initialDepartment, initialCountry, initialContinent, countries, departments }: {
  language: Language; fixedScope?: GeographicScope; initialScope?: GeographicScope; initialDepartment?: string; initialCountry?: string; initialContinent?: string
  countries: { code: string; name: string; continent: string }[]; departments: { code: string; name: string }[]
}) {
  const [scope, setScope] = useState(initialScope ?? '')
  const [department, setDepartment] = useState(initialDepartment ?? '')
  const [continent, setContinent] = useState(initialContinent ?? '')
  const [country, setCountry] = useState(initialCountry ?? '')
  const text = labels[language]
  const names = new Intl.DisplayNames([language === 'ht' ? 'fr' : language], { type: 'region' })
  return <>
    {!fixedScope && <label><span>{text[0]}</span><select name="geographic_scope" value={scope} onChange={e => { setScope(e.target.value); setDepartment(''); setContinent(''); setCountry('') }}><option value="">{text[1]}</option>{(['regional', 'national', 'international'] as const).map((s, i) => <option key={s} value={s}>{text[i + 2]}</option>)}</select></label>}
    {scope === 'regional' && <label><span>{text[5]}</span><select name="department_code" value={department} onChange={e => setDepartment(e.target.value)}><option value="">{text[6]}</option>{departments.map(d => <option key={d.code} value={d.code}>{d.name}</option>)}</select></label>}
    {scope === 'international' && <>
      <label><span>{text[7]}</span><select name="continent" value={continent} onChange={e => { const next = e.target.value; setContinent(next); if (next && !countries.some(c => c.code === country && c.continent === next)) setCountry('') }}><option value="">{text[8]}</option>{continents.map((c, i) => <option key={c} value={c}>{continentLabels[language][i]}</option>)}</select></label>
      <label><span>{text[9]}</span><select name="country_code" value={country} onChange={e => setCountry(e.target.value)}><option value="">{text[10]}</option>{countries.filter(c => c.code !== 'HT' && (!continent || c.continent === continent)).map(c => <option key={c.code} value={c.code}>{names.of(c.code) ?? c.name}</option>)}</select></label>
    </>}
  </>
}
