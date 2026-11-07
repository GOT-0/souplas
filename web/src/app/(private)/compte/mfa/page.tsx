import { redirect } from 'next/navigation'
import { ApiError, protectedApi, type Me } from '@/lib/private-api'
import { AccountFrame } from '../account-ui'
import { MFAForms } from './mfa-forms'

export default async function MFAPage() {
  let me: Me
  try { me = await protectedApi<Me>('/auth/me') }
  catch (error) { if (error instanceof ApiError && error.status === 401) redirect('/session/refresh?next=/compte/mfa'); throw error }
  if (me.mfa_enabled) redirect('/redaction')
  return <AccountFrame eyebrow="Accès rédaction" title="Protégez votre compte." description="Les comptes de l’équipe utilisent une double authentification. Configurez-la avant d’accéder aux outils éditoriaux."><MFAForms /></AccountFrame>
}
