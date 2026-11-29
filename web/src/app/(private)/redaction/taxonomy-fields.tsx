import { api } from '@/lib/private-api'
import { TaxonomyFieldsClient } from './taxonomy-fields-client'

type Props = { scope?: string | null; category?: string | null; selectedTopics?: string[]; countryCode?: string | null; departmentCode?: string | null; locality?: string | null; legacyCategory?: string | null; needsReview?: boolean }

export async function TaxonomyFields(props: Props) {
  const [countries, departments] = await Promise.all([
    api<{ code: string; name: string; continent: string }[]>('/publications/geography/countries'),
    api<{ code: string; name: string }[]>('/publications/geography/departments'),
  ])
  return <TaxonomyFieldsClient {...props} countries={countries} departments={departments} />
}
