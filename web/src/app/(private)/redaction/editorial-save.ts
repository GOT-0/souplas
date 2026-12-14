'use server'

import { actionApi, ApiError, type AssignedTranslation, type Publication, type Translation } from '@/lib/private-api'
import type { RichDocument } from '@/lib/rich-text'

export type EditorialDraft = { slug: string; title: string; excerpt: string; body: string; body_document: RichDocument | null; public_references: string; references_document: RichDocument | null; reason?: string }
function path(id: string, language: string, assigned: boolean): string | null {
  if (!/^[0-9a-f-]{36}$/i.test(id) || !['fr', 'ht', 'en'].includes(language)) return null
  return assigned ? `/editorial/assigned-translations/${id}/${language}` : `/editorial/publications/${id}/translations/${language}`
}
export async function saveEditorialDraft(id: string, language: string, assigned: boolean, version: number, draft: EditorialDraft): Promise<{ ok: true; version: number } | { ok: false; conflict: boolean; message: string }> {
  const endpoint = path(id, language, assigned)
  if (!endpoint) return { ok: false, conflict: false, message: 'Article ou langue invalide.' }
  try {
    const result = await actionApi<Publication | AssignedTranslation>(endpoint, { method: 'PUT', body: JSON.stringify({ ...draft, expected_version: version, reason: draft.reason?.trim() || null }) })
    return { ok: true, version: result.version }
  } catch (error) {
    return { ok: false, conflict: error instanceof ApiError && error.status === 409, message: error instanceof ApiError && error.status === 409 ? 'La version du serveur a changé. Votre saisie est conservée.' : 'Échec de la sauvegarde. Vérifiez le contenu et la connexion puis réessayez.' }
  }
}
export async function readEditorialDraft(id: string, language: string, assigned: boolean): Promise<{ version: number; translation: Translation } | null> {
  if (!path(id, language, assigned)) return null
  try {
    if (assigned) { const item = await actionApi<AssignedTranslation>(path(id, language, true)!); return { version: item.version, translation: item.translation } }
    const publication = await actionApi<Publication>(`/editorial/publications/${id}`)
    const translation = publication.translations?.find(t => t.language === language)
    return translation ? { version: publication.version, translation } : null
  } catch { return null }
}
