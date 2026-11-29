export function safeArticleReturn(value: string): string | null {
  if (value === '/compte/commentaires') return value
  return /^\/(?:fr|ht|en)\/articles\/[a-z0-9]+(?:-[a-z0-9]+)*$/.test(value) && value.length <= 180 ? value : null
}
