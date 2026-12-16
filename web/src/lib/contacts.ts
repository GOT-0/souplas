import 'server-only'

export type ContactSummary = {
  id: string; language: 'fr' | 'ht' | 'en'; name: string; subject: string;
  publication_id: string | null; article_title: string | null; article_slug: string | null; article_version: number | null;
  status: 'new' | 'processed'; version: number; created_at: string; processed_at: string | null; processed_by: string | null;
}
export type ContactDetail = ContactSummary & { email: string; message: string; events: { actor_id: string | null; version: number; action: string; occurred_at: string }[] }
export type ContactPage = { items: ContactSummary[]; total: number; limit: number; offset: number }
export function contactDate(value: string): string { return new Intl.DateTimeFormat('fr', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'America/Port-au-Prince' }).format(new Date(value)) }
