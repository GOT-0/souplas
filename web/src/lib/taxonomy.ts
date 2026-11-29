import type { Language } from './locale'

export const themes = ['regions', 'haiti', 'grands-enjeux'] as const
export type Theme = (typeof themes)[number]
export type GeographicScope = 'regional' | 'national' | 'international'
export type EditorialCategory =
  | 'vie-locale'
  | 'economie'
  | 'societe'
  | 'culture'
  | 'sport'
  | 'institutions'
  | 'politique'
  | 'editorial'
  | 'geopolitique'
  | 'technologie-numerique'
  | 'justice-securite'
  | 'sciences-recherche'
  | 'education' | 'sante' | 'environnement' | 'faits-marquants'
export type EditorialTopic = EditorialCategory | 'initiatives-citoyennes'
export const rubrics = [
  'editorial',
  'economie',
  'sport',
  'societe',
  'culture',
  'politique',
  'geopolitique',
  'education',
  'sante',
  'environnement',
  'technologie-numerique',
  'justice-securite',
  'sciences-recherche',
  'faits-marquants',
] as const
export type EditorialRubric = (typeof rubrics)[number]

export function isEditorialRubric(value: string): value is EditorialRubric {
  return (rubrics as readonly string[]).includes(value)
}

export const themeSections: Record<Theme, readonly string[]> = {
  regions: ['vie-locale', 'economie', 'societe', 'culture', 'sport', 'institutions'],
  haiti: ['politique', 'economie', 'societe', 'faits-marquants'],
  'grands-enjeux': ['environnement', 'sante', 'education', 'initiatives-citoyennes'],
}

const labels: Record<Language, Record<string, string>> = {
  fr: {
    regions: 'Régions', haiti: 'Haïti', 'grands-enjeux': 'Grands enjeux',
    'vie-locale': 'Vie locale', economie: 'Économie', societe: 'Société', culture: 'Culture',
    sport: 'Sport', institutions: 'Institutions', politique: 'Politique',
    'faits-marquants': 'Faits marquants', environnement: 'Environnement', sante: 'Santé',
    education: 'Éducation', 'initiatives-citoyennes': 'Initiatives citoyennes',
    editorial: 'Éditorial', geopolitique: 'Géopolitique',
    'technologie-numerique': 'Technologie & Numérique',
    'justice-securite': 'Justice & Sécurité', 'sciences-recherche': 'Sciences & Recherche',
  },
  ht: {
    regions: 'Rejyon', haiti: 'Ayiti', 'grands-enjeux': 'Gwo defi',
    'vie-locale': 'Lavi lokal', economie: 'Ekonomi', societe: 'Sosyete', culture: 'Kilti',
    sport: 'Espò', institutions: 'Enstitisyon', politique: 'Politik',
    'faits-marquants': 'Pwen enpòtan', environnement: 'Anviwònman', sante: 'Sante',
    education: 'Edikasyon', 'initiatives-citoyennes': 'Inisyativ sitwayen',
    editorial: 'Editoryal', geopolitique: 'Jeopolitik',
    'technologie-numerique': 'Teknoloji & Dijital',
    'justice-securite': 'Jistis & Sekirite', 'sciences-recherche': 'Syans & Rechèch',
  },
  en: {
    regions: 'Regions', haiti: 'Haiti', 'grands-enjeux': 'Major issues',
    'vie-locale': 'Local life', economie: 'Economy', societe: 'Society', culture: 'Culture',
    sport: 'Sports', institutions: 'Institutions', politique: 'Politics',
    'faits-marquants': 'Highlights', environnement: 'Environment', sante: 'Health',
    education: 'Education', 'initiatives-citoyennes': 'Civic initiatives',
    editorial: 'Editorial', geopolitique: 'Geopolitics',
    'technologie-numerique': 'Technology & Digital', 'justice-securite': 'Justice & Security',
    'sciences-recherche': 'Science & Research',
  },
}

export function taxonomyLabel(language: Language, code: string): string {
  return labels[language][code] ?? code
}

export function isTheme(value: string): value is Theme {
  return themes.includes(value as Theme)
}

export function sectionFilter(theme: Theme, section?: string): { geographic_scope?: GeographicScope; category?: EditorialCategory; topic?: EditorialTopic; major_issues?: boolean } {
  const geographic_scope = theme === 'regions' ? 'regional' : theme === 'haiti' ? 'national' : undefined
  if (!section) return geographic_scope ? { geographic_scope } : { major_issues: true }
  if (theme === 'grands-enjeux' || section === 'faits-marquants') return { ...(geographic_scope ? { geographic_scope } : {}), topic: section as EditorialTopic }
  return { geographic_scope, category: section as EditorialCategory }
}

export function themeHref(language: Language, theme: Theme, section?: string): string {
  return `/${language}/themes/${theme}${section ? `/${section}` : ''}`
}
