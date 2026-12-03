export function safeSessionTarget(value: string | null | undefined): string {
  if (!value || value.length > 2048) return '/redaction'
  if (value === '/compte/commentaires') return value
  if (!/^\/redaction(?:\/[a-z0-9_-]+)*(?:\?[^#\r\n]*)?$/.test(value)) return '/redaction'
  return value
}
