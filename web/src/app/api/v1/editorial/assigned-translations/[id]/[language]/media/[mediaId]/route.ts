import { privateImage } from '@/lib/private-image'
export async function GET(_request: Request, { params }: { params: Promise<{ id: string; language: string; mediaId: string }> }) {
  const { id, language, mediaId } = await params
  if (!/^[0-9a-f-]{36}$/i.test(id) || !/^[0-9a-f-]{36}$/i.test(mediaId) || !['fr', 'ht', 'en'].includes(language)) return new Response(null, { status: 404 })
  return privateImage(`/editorial/assigned-translations/${id}/${language}/media/${mediaId}`)
}
