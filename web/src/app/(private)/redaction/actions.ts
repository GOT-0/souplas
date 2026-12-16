'use server'

import { revalidatePath } from 'next/cache'
import { redirect } from 'next/navigation'
import { actionApi, errorMessage, type Proposal, type Report, type Publication } from '@/lib/private-api'

const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
function value(data: FormData, key: string): string { return String(data.get(key) ?? '').trim() }
function id(data: FormData, key: string): string { const result = value(data, key); if (!uuid.test(result)) throw new Error('invalid identifier'); return result }
function version(data: FormData): number { const result = Number(value(data, 'version')); if (!Number.isInteger(result) || result < 1) throw new Error('invalid version'); return result }
function body(data: FormData, keys: string[]): Record<string, string> { return Object.fromEntries(keys.map(key => [key, value(data, key)])) }
function json(method: string, payload: object): RequestInit { return { method, body: JSON.stringify(payload) } }
function choose(value: string, allowed: string[]): string { if (!allowed.includes(value)) throw new Error('invalid choice'); return value }
function sources(data: FormData): { label: string; url: string | null; notes: string | null }[] {
  return value(data, 'sources').split('\n').map(line => line.trim()).filter(Boolean).map(line => {
    const [label, url, ...notes] = line.split('|').map(part => part.trim())
    return { label, url: url || null, notes: notes.join(' | ') || null }
  })
}

export async function workspaceAction(data: FormData): Promise<void> {
  const kind = value(data, 'kind')
  let target = '/redaction'
  try {
    if (kind === 'proposal-create') {
      const proposal = await actionApi<Proposal>('/reporting/proposals', json('POST', { ...body(data, ['title', 'summary']), location: value(data, 'location') || null }))
      target = `/redaction/propositions/${proposal.id}`
    } else if (kind === 'proposal-save') {
      const proposalId = id(data, 'id'); target = `/redaction/propositions/${proposalId}`
      await actionApi(`/reporting/proposals/${proposalId}`, json('PUT', { expected_version: version(data), ...body(data, ['title', 'summary']), location: value(data, 'location') || null }))
    } else if (kind === 'proposal-submit' || kind === 'proposal-accept' || kind === 'proposal-reject') {
      const proposalId = id(data, 'id'); target = `/redaction/propositions/${proposalId}`
      const payload = kind === 'proposal-submit' ? { expected_version: version(data) } : { expected_version: version(data), decision: kind === 'proposal-accept' ? 'accept' : 'reject', reporter_id: value(data, 'reporter_id') || null, reason: value(data, 'reason') || null }
      await actionApi(`/reporting/proposals/${proposalId}/${kind === 'proposal-submit' ? 'submit' : 'decision'}`, json('POST', payload))
    } else if (kind === 'report-create') {
      const report = await actionApi<Report>('/reporting/reports', json('POST', { proposal_id: id(data, 'proposal_id'), ...body(data, ['title', 'body']), language: choose(value(data, 'language'), ['fr', 'ht', 'en']), sources: sources(data) }))
      target = `/redaction/rapports/${report.id}`
    } else if (kind === 'report-save' || kind === 'report-submit' || kind === 'report-accept' || kind === 'report-changes') {
      const reportId = id(data, 'id'); target = `/redaction/rapports/${reportId}`
      const endpoint = kind === 'report-save' ? '' : kind === 'report-submit' ? '/submit' : '/review'
      const payload = kind === 'report-save' ? { expected_version: version(data), ...body(data, ['title', 'body']), language: choose(value(data, 'language'), ['fr', 'ht', 'en']), sources: sources(data) } : kind === 'report-submit' ? { expected_version: version(data) } : { expected_version: version(data), decision: kind === 'report-accept' ? 'accept' : 'request_changes', reason: value(data, 'reason') || null }
      await actionApi(`/reporting/reports/${reportId}${endpoint}`, json(kind === 'report-save' ? 'PUT' : 'POST', payload))
    } else if (kind === 'publication-start') {
      target = '/redaction/publications/nouvelle'
      const publication = await actionApi<Publication>('/editorial/publications', json('POST', {
        language: choose(value(data, 'language'), ['fr', 'ht', 'en']),
        title: value(data, 'title'),
      }))
      revalidatePath('/redaction/publications')
      target = `/redaction/publications/${publication.id}`
    } else if (kind === 'publication-create') {
      if (value(data, 'media_id') && !value(data, 'alt_text')) throw new Error('Décrivez l’image sélectionnée dans le texte alternatif.')
      const coverMedia = value(data, 'media_id') ? { media_id: id(data, 'media_id'), alt_text: value(data, 'alt_text'), caption: value(data, 'caption') || null } : null
      const publication = await actionApi<Publication>('/editorial/publications', json('POST', { source_report_id: id(data, 'source_report_id'), language: choose(value(data, 'language'), ['fr', 'ht', 'en']), geographic_scope: choose(value(data, 'geographic_scope'), ['regional', 'national', 'international']), category: value(data, 'category'), country_code: value(data, 'country_code') || null, department_code: value(data, 'department_code') || null, locality: value(data, 'locality') || null, topics: data.getAll('topics').map(String), ...body(data, ['slug', 'title', 'excerpt', 'body']), cover_media: coverMedia }))
      target = `/redaction/publications/${publication.id}`
    } else if (kind === 'taxonomy-save') {
      const publicationId = id(data, 'id'); target = `/redaction/publications/${publicationId}`
      await actionApi(`/editorial/publications/${publicationId}/taxonomy`, json('PUT', { expected_version: version(data), geographic_scope: choose(value(data, 'geographic_scope'), ['regional', 'national', 'international']), category: value(data, 'category'), country_code: value(data, 'country_code') || null, department_code: value(data, 'department_code') || null, locality: value(data, 'locality') || null, topics: data.getAll('topics').map(String) }))
    } else if (kind === 'publication-signature') {
      const publicationId = id(data, 'id'); target = `/redaction/publications/${publicationId}`
      await actionApi(`/editorial/publications/${publicationId}/signature`, json('PUT', { expected_version: version(data), signature: value(data, 'signature'), reason: value(data, 'reason') }))
    } else if (kind === 'publication-direct-publish') {
      const publicationId = id(data, 'id'); target = `/redaction/publications/${publicationId}`
      if (value(data, 'confirmation') !== 'yes' || !value(data, 'reason')) throw new Error('Confirmez la publication directe et indiquez un motif.')
      await actionApi(`/editorial/publications/${publicationId}/direct-publish`, json('POST', {
        expected_version: version(data), reason: value(data, 'reason'), confirm_exception: true,
      }))
    } else if (kind === 'publication-publish') {
      const publicationId = id(data, 'id'); target = `/redaction/publications/${publicationId}`
      if (value(data, 'confirmation') !== 'yes') throw new Error('Confirmez la mise en ligne de la sélection.')
      const selections = data.getAll('release_selection').map(item => {
        const match = /^(fr|ht|en):([1-9][0-9]*)$/.exec(String(item))
        if (!match) throw new Error('Rechargez les versions approuvées avant de publier.')
        return { language: match[1], approved_version: Number(match[2]) }
      })
      if (!selections.length || selections.length > 3 || new Set(selections.map(item => item.language)).size !== selections.length) throw new Error('Choisissez de une à trois langues distinctes.')
      await actionApi(`/editorial/publications/${publicationId}/publish`, json('POST', { expected_version: version(data), selections, confirm_publication: true }))
    } else if (['publication-submit', 'publication-approve', 'publication-changes', 'publication-reject'].includes(kind)) {
      const publicationId = id(data, 'id'); target = `/redaction/publications/${publicationId}`
      const endpoint = kind === 'publication-submit' ? 'submit' : 'review'
      const payload = endpoint === 'review' ? { expected_version: version(data), decision: kind === 'publication-approve' ? 'approve' : kind === 'publication-reject' ? 'reject' : 'request_changes', reason: value(data, 'reason') || null } : { expected_version: version(data) }
      await actionApi(`/editorial/publications/${publicationId}/${endpoint}`, json('POST', payload))
    } else if (['withdrawal-request', 'withdrawal-accept', 'withdrawal-refuse', 'publication-withdraw'].includes(kind)) {
      const publicationId = id(data, 'id')
      target = `/redaction/publications/${publicationId}`
      const endpoint = `/editorial/publications/${publicationId}`
      const payload = { expected_version: version(data), reason: value(data, 'reason') }
      if (!payload.reason) throw new Error('Indiquez un motif.')
      if (['withdrawal-accept', 'publication-withdraw'].includes(kind) && value(data, 'confirmation') !== 'yes') {
        throw new Error('Confirmez le retrait du site.')
      }
      if (kind === 'publication-withdraw') {
        await actionApi(`${endpoint}/withdraw`, json('POST', payload))
      } else if (kind === 'withdrawal-request') {
        await actionApi(`${endpoint}/withdrawal-requests`, json('POST', { ...payload, request_id: id(data, 'request_id') }))
      } else {
        await actionApi(`${endpoint}/withdrawal-requests/${id(data, 'request_id')}/decision`,
          json('POST', { ...payload, decision: kind === 'withdrawal-accept' ? 'accept' : 'refuse' }))
      }
      revalidatePath('/redaction/publications')
      revalidatePath('/redaction/publications/retraits')
    } else if (kind === 'publication-reopen') {
      const publicationId = id(data, 'id'); target = `/redaction/publications/${publicationId}`
      const reason = value(data, 'reason')
      if (!reason) throw new Error('Indiquez le motif de la réouverture.')
      await actionApi(`/editorial/publications/${publicationId}/reopen`, json('POST', { expected_version: version(data), reason }))
    } else if (kind.startsWith('homepage-')) {
      target = '/redaction/publications/une'
      const current = await actionApi<{ version: number; publication_ids: string[] }>('/editorial/homepage-selection')
      if (current.version !== version(data)) throw new Error('La une a changé. Rechargez la page.')
      const ids = [...current.publication_ids]
      if (kind === 'homepage-add') {
        const chosen = id(data, 'publication_id')
        if (ids.includes(chosen) || ids.length >= 3) throw new Error('La une accepte trois articles distincts au maximum.')
        ids.push(chosen)
      } else if (kind === 'homepage-remove') {
        const index = ids.indexOf(id(data, 'publication_id'))
        if (index < 0) throw new Error('Article absent de la une.')
        ids.splice(index, 1)
      } else if (kind === 'homepage-up' || kind === 'homepage-down') {
        const index = ids.indexOf(id(data, 'publication_id'))
        const other = index + (kind === 'homepage-up' ? -1 : 1)
        if (index < 0 || other < 0 || other >= ids.length) throw new Error('Déplacement impossible.')
        ;[ids[index], ids[other]] = [ids[other], ids[index]]
      } else if (kind === 'homepage-reset') {
        ids.length = 0
      } else throw new Error('unknown action')
      await actionApi('/editorial/homepage-selection', json('PUT', { expected_version: current.version, publication_ids: ids }))
      revalidatePath('/fr'); revalidatePath('/ht'); revalidatePath('/en')
    } else if (kind === 'publication-restore') {
      const publicationId = id(data, 'id')
      target = `/redaction/publications/${publicationId}`
      const revisionVersion = Number(value(data, 'revision_version'))
      const reason = value(data, 'reason')
      if (!Number.isInteger(revisionVersion) || revisionVersion < 1 || !reason) throw new Error('Renseignez la révision et le motif.')
      await actionApi(`/editorial/publications/${publicationId}/restore`, json('POST', { expected_version: version(data), revision_version: revisionVersion, reason }))
    } else if (['translation-assign', 'translation-review-approve', 'translation-review-changes', 'translation-review-reject', 'translation-reopen', 'translation-publish', 'translation-withdraw'].includes(kind)) {
      const publicationId = id(data, 'id'); target = `/redaction/publications/${publicationId}`
      const language = choose(value(data, 'language'), ['fr', 'ht', 'en'])
      const endpoint = `/editorial/publications/${publicationId}/translations/${language}`
      if (kind === 'translation-assign') {
        const sourceVersion = Number(value(data, 'source_version'))
        if (!Number.isInteger(sourceVersion) || sourceVersion < 1) throw new Error('Choisissez une version source approuvée.')
        await actionApi(`${endpoint}/assign`, json('POST', {
          expected_version: version(data), assigned_to: id(data, 'assigned_to'), source_version: sourceVersion,
          instructions: value(data, 'instructions') || null,
          due_at: value(data, 'due_at') ? `${value(data, 'due_at')}T23:59:59Z` : null,
        }))
      } else if (kind.startsWith('translation-review-')) {
        await actionApi(`${endpoint}/review`, json('POST', { expected_version: version(data), decision: kind.endsWith('approve') ? 'approve' : kind.endsWith('reject') ? 'reject' : 'request_changes', reason: value(data, 'reason') || null }))
      } else if (kind === 'translation-reopen') {
        if (!value(data, 'reason')) throw new Error('Indiquez un motif de réouverture.')
        await actionApi(`${endpoint}/reopen`, json('POST', { expected_version: version(data), reason: value(data, 'reason') }))
      } else if (kind === 'translation-publish') {
        if (value(data, 'confirmation') !== 'yes') throw new Error('Confirmez la mise en ligne de cette langue.')
        const approvedVersion = Number(value(data, 'approved_version'))
        if (!Number.isInteger(approvedVersion) || approvedVersion < 1) throw new Error('Rechargez la version approuvée avant de publier.')
        await actionApi(`${endpoint}/publish`, json('POST', { expected_version: version(data), approved_version: approvedVersion, confirm_publication: true }))
      } else {
        if (value(data, 'confirmation') !== 'yes' || !value(data, 'reason')) throw new Error('Confirmez le retrait et indiquez un motif.')
        await actionApi(`${endpoint}/withdraw`, json('POST', { expected_version: version(data), reason: value(data, 'reason') }))
      }
    } else if (kind === 'translation-assigned-save' || kind === 'translation-assigned-submit') {
      const publicationId = id(data, 'id')
      const language = choose(value(data, 'language'), ['fr', 'ht', 'en'])
      target = `/redaction/traductions/${publicationId}/${language}`
      const endpoint = `/editorial/assigned-translations/${publicationId}/${language}`
      if (kind === 'translation-assigned-save') {
        await actionApi(endpoint, json('PUT', { expected_version: version(data), ...body(data, ['slug', 'title', 'excerpt', 'body']), reason: value(data, 'reason') || null }))
      } else {
        await actionApi(`${endpoint}/submit`, json('POST', { expected_version: version(data) }))
      }
    } else if (kind === 'translation-add' || kind === 'translation-save') {
      const publicationId = id(data, 'id'); target = `/redaction/publications/${publicationId}`
      const language = choose(value(data, 'language'), ['fr', 'ht', 'en'])
      const payload = { expected_version: version(data), ...body(data, ['slug', 'title', 'excerpt', 'body']), reason: value(data, 'reason') || null }
      await actionApi(`/editorial/publications/${publicationId}/translations${kind === 'translation-save' ? `/${language}` : ''}`, json(kind === 'translation-save' ? 'PUT' : 'POST', kind === 'translation-add' ? { ...payload, language } : payload))
    } else if (kind === 'media-upload') {
      target = '/redaction/medias'
      const upload = new FormData()
      for (const key of ['file', 'title', 'credit', 'license']) { const item = data.get(key); if (item) upload.set(key, item) }
      await actionApi('/media', { method: 'POST', body: upload })
    } else if (kind === 'media-attach') {
      const publicationId = id(data, 'id'); target = `/redaction/publications/${publicationId}`
      await actionApi(`/editorial/publications/${publicationId}/media`, json('POST', { expected_version: version(data), media_id: id(data, 'media_id'), language: choose(value(data, 'language'), ['fr', 'ht', 'en']), position: Number(value(data, 'position') || 0), is_cover: data.get('is_cover') === 'on', alt_text: value(data, 'alt_text'), caption: value(data, 'caption') || null }))
    } else if (kind === 'media-detach') {
      const publicationId = id(data, 'id'); target = `/redaction/publications/${publicationId}`
      const language = choose(value(data, 'language'), ['fr', 'ht', 'en'])
      const mediaId = id(data, 'media_id')
      const reason = value(data, 'reason')
      if (!reason) throw new Error('Indiquez le motif du retrait de cette image.')
      await actionApi(`/editorial/publications/${publicationId}/media/${language}/${mediaId}`, json('DELETE', { expected_version: version(data), reason }))
    } else if (kind === 'role-assign' || kind === 'role-revoke') {
      target = '/redaction/equipe'
      const userId = id(data, 'user_id')
      const roleCode = choose(value(data, 'role_code'), ['reader', 'reporter', 'translator', 'editor', 'admin', 'super_admin'])
      await actionApi(`/identity/users/${userId}/roles${kind === 'role-revoke' ? '/revoke' : ''}`, json('POST', { role_code: roleCode }))
    } else if (kind === 'user-activate') {
      target = '/redaction/equipe'
      await actionApi(`/identity/users/${id(data, 'user_id')}/activate`, { method: 'POST' })
    } else if (kind === 'comment-moderate') {
      target = '/redaction/administration/moderation'
      const decision = choose(value(data, 'decision'), ['approve', 'reject', 'hide', 'delete'])
      await actionApi(`/community/moderation/comments/${id(data, 'id')}`, json('POST', { expected_version: version(data), decision, reason: decision === 'approve' ? null : value(data, 'reason') }))
    } else if (kind === 'report-resolve') {
      target = '/redaction/administration/moderation'
      const hide = data.get('hide_comment') === 'on'
      await actionApi(`/community/moderation/reports/${id(data, 'id')}/resolve`, json('POST', { expected_version: version(data), decision: choose(value(data, 'decision'), ['resolve', 'dismiss']), reason: value(data, 'reason'), hide_comment: hide, comment_expected_version: hide ? Number(value(data, 'comment_version')) : null }))
    } else { throw new Error('unknown action') }
  } catch (error) {
    redirect(`${target}?erreur=${encodeURIComponent(errorMessage(error))}`)
  }
  revalidatePath(target)
  redirect(`${target}?succes=1`)
}
