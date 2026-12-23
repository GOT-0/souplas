'use client'

import { useEffect, useState } from 'react'

const pendingDrafts = new Map<string, Set<string>>()
export function setEditorialDraftPending(id: string, language: string, pending: boolean) {
  const languages = pendingDrafts.get(id) ?? new Set<string>()
  if (pending) languages.add(language); else languages.delete(language)
  if (languages.size) pendingDrafts.set(id, languages); else pendingDrafts.delete(id)
  window.dispatchEvent(new CustomEvent('souplas:editor-pending'))
}

export function EditorSubmitButton({ id, label, disabled = false, className = 'primary-button' }: { id: string; label: string; disabled?: boolean; className?: string }) {
  const [pending, setPending] = useState(false)
  useEffect(() => {
    const sync = () => setPending(Boolean(pendingDrafts.get(id)?.size))
    sync(); window.addEventListener('souplas:editor-pending', sync)
    return () => window.removeEventListener('souplas:editor-pending', sync)
  }, [id])
  return <><button type="submit" className={className} disabled={disabled || pending} title={pending ? 'Attendez la sauvegarde de toutes les langues avant de continuer.' : undefined}>{label}</button>{pending && <p className="fine-print">La saisie doit être enregistrée avant cette action.</p>}</>
}
