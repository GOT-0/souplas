'use server'

import { revalidatePath } from 'next/cache'
import { redirect } from 'next/navigation'
import { actionApi } from '@/lib/private-api'

export async function changeContactStatus(form: FormData) {
  const id = String(form.get('id') ?? '')
  const status = String(form.get('status') ?? '')
  const version = Number(form.get('version'))
  if (!/^[0-9a-f-]{36}$/i.test(id) || !['new', 'processed'].includes(status) || !Number.isInteger(version) || version < 1) redirect('/redaction/contacts')
  let failed = false
  try { await actionApi(`/editorial/contacts/${id}`, { method: 'PUT', body: JSON.stringify({ status, expected_version: version }) }) }
  catch { failed = true }
  if (failed) redirect(`/redaction/contacts/${id}?error=1`)
  revalidatePath('/redaction/contacts')
  revalidatePath(`/redaction/contacts/${id}`)
  redirect(`/redaction/contacts/${id}?saved=1`)
}
