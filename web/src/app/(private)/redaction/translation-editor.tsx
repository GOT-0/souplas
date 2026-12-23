'use client'

import { useEffect, useRef, useState } from 'react'
import { useRouter } from 'next/navigation'
import { RichEditor } from '@/components/rich-editor'
import { RichText } from '@/components/rich-text'
import { setEditorialDraftPending } from '@/components/editor-submit-button'
import { documentText, plainDocument, type EditorialMedia, type RichDocument } from '@/lib/rich-text'
import type { Translation } from '@/lib/private-api'
import { readEditorialDraft, saveEditorialDraft, type EditorialDraft } from './editorial-save'

function draftFrom(item: Translation, media: EditorialMedia[]): EditorialDraft {
  const document = item.body_document ?? plainDocument(item.body, media)
  const references = item.references_document ?? plainDocument(item.public_references ?? '')
  return { slug: item.slug, title: item.title, excerpt: item.excerpt, body: documentText(document), body_document: document, public_references: documentText(references), references_document: references }
}

export default function TranslationEditor({ id, version, translation, userId, assigned = false, media = [], library = [], slugFrozen = false }: {
  id: string; version: number; translation: Translation; userId: string; assigned?: boolean; media?: EditorialMedia[]; library?: (EditorialMedia & { title?: string })[]; slugFrozen?: boolean
}) {
  const router = useRouter()
  const [draft, setDraft] = useState(() => draftFrom(translation, media))
  const current = useRef(draft)
  const expectedVersion = useRef(version)
  const saving = useRef(false)
  const dirtyRef = useRef(false)
  const [dirty, setDirty] = useState(false)
  const [status, setStatus] = useState('Aucune modification en attente.')
  const [conflict, setConflict] = useState(false)
  const [retry, setRetry] = useState(0)
  const [preview, setPreview] = useState(false)
  const [resetKey, setResetKey] = useState(0)
  const [recovery, setRecovery] = useState<EditorialDraft | null>(null)
  const [server, setServer] = useState<{ version: number; translation: Translation } | null>(null)
  const key = `souplas-draft:${userId}:${id}:${translation.language}`
  const options = [...new Map([...library, ...media].map(item => [item.media_id, item])).values()]
  const mediaBase = assigned ? `/api/v1/editorial/assigned-translations/${id}/${translation.language}/media` : '/api/v1/media/preview'

  useEffect(() => {
    if (version === expectedVersion.current && !dirtyRef.current && !saving.current) setEditorialDraftPending(id, translation.language, false)
    if (version <= expectedVersion.current || saving.current) return
    if (dirtyRef.current) { setConflict(true); setStatus('La version du serveur a changé. Votre saisie est conservée.'); return }
    expectedVersion.current = version
    const next = draftFrom(translation, media)
    current.current = next; setDraft(next); setResetKey(value => value + 1)
  }, [version, translation, media, id])
  useEffect(() => () => setEditorialDraftPending(id, translation.language, false), [id, translation.language])

  useEffect(() => {
    try { const stored = sessionStorage.getItem(key); if (stored) { const copy = JSON.parse(stored) as EditorialDraft; if (JSON.stringify(copy) !== JSON.stringify(current.current)) setRecovery(copy); else sessionStorage.removeItem(key) } } catch { /* Recovery storage is optional. */ }
  }, [key])
  useEffect(() => {
    if (!dirty) return
    const warn = (event: BeforeUnloadEvent) => { event.preventDefault(); event.returnValue = '' }
    window.addEventListener('beforeunload', warn)
    try { sessionStorage.setItem(key, JSON.stringify(draft)) } catch { /* Manual export remains available. */ }
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty, draft, key])

  function edit(change: Partial<EditorialDraft>) {
    const next = { ...current.current, ...change }
    current.current = next; dirtyRef.current = true; setEditorialDraftPending(id, translation.language, true); setDraft(next); setDirty(true); setStatus('Modifications non enregistrées.')
  }
  async function save() {
    if (saving.current || conflict) return
    const sent = current.current
    saving.current = true; setStatus('Sauvegarde en cours…')
    let result: Awaited<ReturnType<typeof saveEditorialDraft>>
    try { result = await saveEditorialDraft(id, translation.language, assigned, expectedVersion.current, sent) }
    catch { saving.current = false; setStatus('Connexion interrompue. Votre saisie est conservée ; réessayez la sauvegarde.'); return }
    saving.current = false
    if (!result.ok) { setStatus(result.message); setConflict(result.conflict); return }
    expectedVersion.current = result.version
    if (JSON.stringify(sent) !== JSON.stringify(current.current)) { setRetry(value => value + 1); return }
    dirtyRef.current = false; setDirty(false); setStatus(`Modifications enregistrées · version ${result.version}.`)
    if (result.version === version) setEditorialDraftPending(id, translation.language, false)
    try { sessionStorage.removeItem(key) } catch { /* Optional browser recovery. */ }
    router.refresh()
  }
  useEffect(() => {
    if (!dirty || conflict) return
    const timer = window.setTimeout(() => { void save() }, 1200)
    return () => window.clearTimeout(timer)
    // The timer follows the draft; save reads the latest draft and version through refs.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [draft, dirty, conflict, retry])

  function download() {
    const url = URL.createObjectURL(new Blob([JSON.stringify(current.current, null, 2)], { type: 'application/json' }))
    const link = document.createElement('a'); link.href = url; link.download = `souplas-${id}-${translation.language}.json`; link.click(); URL.revokeObjectURL(url)
  }
  return <div className="translation-editor">
    <p className="form-notice" role="status" aria-live="polite">{status}</p>
    {recovery && <section className="form-notice"><p>Une copie de saisie est disponible dans cet onglet.</p><details><summary>Comparer la copie avec la version chargée</summary><div className="editor-comparison"><div><h4>Copie de saisie</h4><p>{recovery.title}</p><RichText document={recovery.body_document} text={recovery.body} /></div><div><h4>Version chargée</h4><p>{draft.title}</p><RichText document={draft.body_document} text={draft.body} /></div></div></details><button type="button" onClick={() => { edit(recovery); setRecovery(null); setResetKey(value => value + 1) }}>Récupérer cette saisie</button><button type="button" onClick={() => { setRecovery(null); try { sessionStorage.removeItem(key) } catch { /* Optional browser recovery. */ } }}>Ignorer la copie</button></section>}
    <div className="stack-form">
      <label>Slug<input value={draft.slug} onChange={e => edit({ slug: e.target.value })} readOnly={slugFrozen} pattern="[a-z0-9]+(-[a-z0-9]+)*" maxLength={160} /></label>
      <label>Titre<input value={draft.title} onChange={e => edit({ title: e.target.value })} maxLength={200} /></label>
      <label>Résumé<textarea value={draft.excerpt} onChange={e => edit({ excerpt: e.target.value })} maxLength={2000} rows={3} /></label>
      <RichEditor resetKey={resetKey} label="Article" value={draft.body_document ?? plainDocument(draft.body)} media={options} mediaBase={mediaBase} onChange={(value: RichDocument) => edit({ body_document: value, body: documentText(value) })} />
      <RichEditor resetKey={resetKey} label="Sources, crédits et références" value={draft.references_document ?? plainDocument(draft.public_references)} simple onChange={value => edit({ references_document: value, public_references: documentText(value) })} />
      <p className="fine-print">Avant soumission, indiquez vos références publiques ou une mention adaptée à un éditorial, une tribune ou un travail original. Les notes privées du Reporting ne sont pas copiées ici.</p>
      <label>Motif de la révision <small>(facultatif)</small><input value={draft.reason ?? ''} onChange={e => edit({ reason: e.target.value })} maxLength={2000} /></label>
      <div className="editor-actions"><button type="button" className="primary-button" disabled={conflict} onClick={() => { void save() }}>{assigned ? 'Enregistrer la traduction' : 'Enregistrer cette version'}</button><button type="button" className="secondary-button" onClick={() => setPreview(!preview)}>{preview ? 'Fermer l’aperçu' : 'Prévisualiser'}</button><button type="button" className="text-button" onClick={download}>Télécharger ma saisie</button></div>
    </div>
    {conflict && <section role="alert" className="form-notice form-notice--error"><p>Conflit de version. Votre texte reste dans l’éditeur et dans la copie de cet onglet.</p><button type="button" onClick={async () => { const latest = await readEditorialDraft(id, translation.language, assigned); setServer(latest); if (!latest) setStatus('Impossible de charger la version du serveur. Réessayez.') }}>Comparer avec le serveur</button>{server && <><div className="editor-comparison"><div><h4>Ma saisie</h4><p>{draft.title}</p><RichText document={draft.body_document} text={draft.body} /><RichText document={draft.references_document} text={draft.public_references} /></div><div><h4>Serveur · version {server.version}</h4><p>{server.translation.title}</p><RichText document={server.translation.body_document} text={server.translation.body} /><RichText document={server.translation.references_document} text={server.translation.public_references} /></div></div><button type="button" onClick={() => { expectedVersion.current = server.version; setConflict(false); setRetry(value => value + 1); setStatus('Votre saisie sera réappliquée à la version comparée.') }}>Réappliquer ma saisie sur cette version</button><button type="button" onClick={() => { setRecovery(current.current); const next = draftFrom(server.translation, media); current.current = next; setDraft(next); setResetKey(value => value + 1); dirtyRef.current = false; setDirty(false); setConflict(false); expectedVersion.current = server.version; router.refresh() }}>Recharger la version serveur et garder ma copie</button></>}</section>}
    {preview && <section className="editor-preview"><h2>Aperçu de cette saisie</h2><h3>{draft.title}</h3><p>{draft.excerpt}</p><RichText document={draft.body_document} text={draft.body} media={options} mediaBase={mediaBase} /><h3>Sources et crédits</h3><RichText document={draft.references_document} text={draft.public_references} /></section>}
  </div>
}
