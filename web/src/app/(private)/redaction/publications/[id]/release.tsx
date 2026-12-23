import { protectedApi } from '@/lib/private-api'
import type { ReleasePlan } from '@/lib/release'
import { ReleaseForm } from './release-form'

export async function PublicationRelease({ id }: { id: string }) {
  const plan = await protectedApi<ReleasePlan>(`/editorial/publications/${id}/release-plan`, {}, `/redaction/publications/${id}`)
  return <ReleaseForm key={plan.expected_version} plan={plan} />
}
