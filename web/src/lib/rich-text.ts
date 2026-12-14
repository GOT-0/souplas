export type RichMark = { type: string; attrs?: { href?: string } }
export type RichNode = { type: string; text?: string; attrs?: Record<string, unknown>; marks?: RichMark[]; content?: RichNode[] }
export type RichDocument = { type: 'doc'; version?: 1; content: RichNode[] }
export type EditorialMedia = { media_id: string; language?: string; alt_text: string; caption?: string | null; credit?: string; license?: string; is_cover?: boolean; width?: number; height?: number; url?: string }
export function safeLink(value: string): boolean {
  try { const url = new URL(value); return value.length <= 2000 && !/[\s\u0000-\u001f\u007f]/.test(value) && ['http:', 'https:'].includes(url.protocol) && Boolean(url.hostname) && !url.username && !url.password } catch { return false }
}
export function plainDocument(text: string, media: EditorialMedia[] = []): RichDocument {
  return { type: 'doc', content: [
    ...text.split(/\n\s*\n/).filter(Boolean).map(paragraph => ({ type: 'paragraph', content: paragraph.split('\n').flatMap((line, i) => [...(i ? [{ type: 'hardBreak' }] : []), ...(line ? [{ type: 'text', text: line }] : [])]) })),
    ...media.filter(item => !item.is_cover).map(item => ({ type: 'image', attrs: { media_id: item.media_id, alt: item.alt_text, caption: item.caption ?? '' } })),
  ] }
}
export function documentText(document: RichDocument): string {
  const visit = (node: RichNode): string => node.type === 'text' ? node.text ?? '' : node.type === 'hardBreak' ? '\n' : (node.content ?? []).map(visit).join(['paragraph', 'heading'].includes(node.type) ? '' : '\n\n')
  return document.content.map(visit).join('\n\n').trim()
}
