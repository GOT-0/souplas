export type ReleaseLanguage = {
  language: 'fr' | 'ht' | 'en'; approved_version: number; title: string; excerpt: string;
  signature: string | null; geographic_scope: string | null; category: string | null; topics: string[];
  country_code: string | null; department_code: string | null; locality: string | null;
  public_references: string; media_count: number; source_version: number | null; approved_at: string;
  can_publish: boolean; warnings: string[];
}
export type ReleasePlan = {
  publication_id: string; expected_version: number; original_language: 'fr' | 'ht' | 'en'; original_required: boolean;
  languages: ReleaseLanguage[]; published_languages: { language: 'fr' | 'ht' | 'en'; published_version: number; title: string }[];
}
