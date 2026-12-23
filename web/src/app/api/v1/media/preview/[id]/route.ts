import { privateImage } from '@/lib/private-image'
export async function GET(_request: Request, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params
  if (!/^[0-9a-f-]{36}$/i.test(id)) return new Response(null, { status: 404 })
  return privateImage(`/media/${id}/preview`)
}
