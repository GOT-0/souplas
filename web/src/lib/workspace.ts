import 'server-only'

import { has, protectedApi, type Me } from './private-api'

const editorialPermissions = ['reporting.propose', 'reporting.read_all', 'publications.read', 'translations.read_assigned', 'media.upload', 'roles.assign', 'users.read', 'comments.moderate', 'analytics.read', 'audit.read', 'newsletter.read', 'newsletter.subscribers.read', 'advertising.read', 'contact.read']

export async function requireMe(returnTo?: '/compte/commentaires' | '/compte/profil' | '/compte/parametres' | '/redaction' | `/redaction/${string}`): Promise<Me> {
  return protectedApi<Me>('/auth/me', {}, returnTo)
}

export function canEnter(me: Me): boolean { return editorialPermissions.some(permission => has(me, permission)) }
