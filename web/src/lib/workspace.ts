import 'server-only'

import { redirect } from 'next/navigation'
import { ApiError, has, protectedApi, type Me } from './private-api'

const editorialPermissions = ['reporting.propose', 'reporting.read_all', 'publications.read', 'media.upload', 'roles.assign', 'users.read', 'comments.moderate', 'analytics.read', 'audit.read']

export async function requireMe(): Promise<Me> {
  try { return await protectedApi<Me>('/auth/me') }
  catch (error) {
    if (error instanceof ApiError && error.status === 401) redirect('/session/refresh?next=/redaction')
    throw error
  }
}

export function canEnter(me: Me): boolean { return editorialPermissions.some(permission => has(me, permission)) }
