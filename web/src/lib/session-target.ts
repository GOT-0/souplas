export function safeSessionTarget(value: string | null | undefined): string {
  if (!value || value.length > 2048) return '/redaction'
  if (['/compte/commentaires', '/compte/profil', '/compte/parametres'].includes(value)) return value
  if (/^\/compte\/(?:profil|parametres)\?lang=(?:fr|ht|en)$/.test(value)) return value
  if (/^\/(?:fr|ht|en)(?:\/[a-z0-9-]+)*(?:\?[^#\r\n]*)?$/.test(value)) return value
  if (!/^\/redaction(?:\/[a-z0-9_-]+)*(?:\?[^#\r\n]*)?$/.test(value)) return '/redaction'
  return value
}
