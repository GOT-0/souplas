import { isLanguage, type Language } from './locale'

export function accountLanguage(value: string | string[] | undefined, preferred?: string): Language {
  if (typeof value === 'string' && isLanguage(value)) return value
  return preferred && isLanguage(preferred) ? preferred : 'fr'
}

export function accountHref(path: 'profil' | 'parametres', language: Language): string {
  return `/compte/${path}?lang=${language}`
}
