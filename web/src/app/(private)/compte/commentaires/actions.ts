'use server'

import { redirect } from 'next/navigation'

import { actionApi, ApiError } from '@/lib/private-api'

const target = '/compte/commentaires'

function fields(data: FormData) {
  const id = String(data.get('id') ?? '')
  const expectedVersion = Number(data.get('version'))
  if (!/^[0-9a-f-]{36}$/i.test(id) || !Number.isSafeInteger(expectedVersion) || expectedVersion < 1) redirect(`${target}?result=invalid`)
  return { id, expectedVersion }
}

function outcome(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 401) return 'login'
    if (error.status === 403) return 'forbidden'
    if (error.status === 409) return 'stale'
    if (error.status === 422) return 'invalid'
    if (error.status === 429) return 'limited'
  }
  return 'unavailable'
}

export async function editOwnComment(data: FormData): Promise<never> {
  const { id, expectedVersion } = fields(data)
  const body = String(data.get('body') ?? '').trim()
  if (!body || body.length > 5000) redirect(`${target}?result=invalid`)
  try {
    await actionApi(`/community/comments/${id}`, { method: 'PUT', body: JSON.stringify({ expected_version: expectedVersion, body }) })
  } catch (error) { redirect(`${target}?result=${outcome(error)}`) }
  redirect(`${target}?result=updated`)
}

export async function deleteOwnComment(data: FormData): Promise<never> {
  const { id, expectedVersion } = fields(data)
  try {
    await actionApi(`/community/comments/${id}`, { method: 'DELETE', body: JSON.stringify({ expected_version: expectedVersion }) })
  } catch (error) { redirect(`${target}?result=${outcome(error)}`) }
  redirect(`${target}?result=deleted`)
}
