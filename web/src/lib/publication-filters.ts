import { isEditorialRubric, type EditorialRubric, type GeographicScope } from './taxonomy'

export type ListingQuery = Record<string, string | string[] | undefined>
type Country = { code: string; continent: string }
export const continents = ['Africa', 'America', 'Antarctica', 'Asia', 'Europe', 'Oceania'] as const

function date(value: string): string | undefined {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return undefined
  const parsed = new Date(`${value}T12:00:00Z`)
  return !Number.isNaN(parsed.getTime()) && parsed.toISOString().slice(0, 10) === value ? value : undefined
}

export function normalizeListingFilters(raw: ListingQuery, countries: Country[], fixedScope?: GeographicScope, fixedRubric?: EditorialRubric) {
  const one = (key: string) => { const v = raw[key]; return (Array.isArray(v) ? v[0] : v) ?? '' }
  const scope = one('geographic_scope')
  const geographicScope = fixedScope ?? (['regional', 'national', 'international'].includes(scope) ? scope as GeographicScope : undefined)
  const rubric = fixedRubric ?? (isEditorialRubric(one('rubric')) ? one('rubric') as EditorialRubric : undefined)
  const departmentCode = geographicScope === 'regional' && /^HT-(AR|CE|GA|NI|ND|NE|NO|OU|SD|SE)$/.test(one('department_code')) ? one('department_code') : undefined
  const continent = geographicScope === 'international' && continents.includes(one('continent') as typeof continents[number]) ? one('continent') : undefined
  const countryCode = geographicScope === 'international' && countries.some(c => c.code === one('country_code') && c.code !== 'HT' && (!continent || c.continent === continent)) ? one('country_code') : undefined
  let publishedFrom = date(one('published_from'))
  let publishedTo = date(one('published_to'))
  if (publishedFrom && publishedTo && publishedFrom > publishedTo) { publishedFrom = undefined; publishedTo = undefined }
  const query = one('q').trim().slice(0, 120)
  const page = /^[1-9][0-9]{0,5}$/.test(one('page')) ? Number(one('page')) : 1
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries({ q: query, rubric: fixedRubric ? undefined : rubric, geographic_scope: fixedScope ? undefined : geographicScope, department_code: departmentCode, country_code: countryCode, continent, published_from: publishedFrom, published_to: publishedTo, page: page > 1 ? String(page) : undefined })) if (value) params.set(key, value)
  const original = new URLSearchParams()
  for (const [key, value] of Object.entries(raw)) { if (Array.isArray(value)) value.forEach(v => original.append(key, v)); else if (value !== undefined) original.set(key, value) }
  original.sort()
  const sorted = new URLSearchParams(params); sorted.sort()
  return { query, page, rubric, geographicScope, departmentCode, countryCode, continent, publishedFrom, publishedTo, params, changed: original.toString() !== sorted.toString() }
}
