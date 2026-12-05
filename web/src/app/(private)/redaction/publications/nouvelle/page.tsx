import { notFound } from 'next/navigation'

import { PendingButton } from '@/components/pending-button'
import { has } from '@/lib/private-api'
import { requireMe } from '@/lib/workspace'
import { workspaceAction } from '../../actions'
import { Back, Notice, PageHead } from '../../workspace-ui'

export default async function NewArticlePage({ searchParams }: {
  searchParams: Promise<Record<string, string | string[] | undefined>>
}) {
  const me = await requireMe('/redaction/publications/nouvelle')
  if (!has(me, 'publications.write')) notFound()
  return <main>
    <Back href="/redaction/publications">Publications</Back>
    <PageHead section="Rédaction" title="Nouvel article" description="Enregistrez un titre de travail. Vous pourrez ensuite compléter le texte et le classement de votre article." />
    <Notice searchParams={searchParams} />
    <form action={workspaceAction} className="workspace-panel stack-form">
      <input type="hidden" name="kind" value="publication-start" />
      <label>Titre de travail<input name="title" maxLength={200} required /></label>
      <label>Langue originale
        <select name="language" defaultValue={me.preferred_language ?? 'fr'}>
          <option value="fr">Français</option>
          <option value="ht">Kreyòl ayisyen</option>
          <option value="en">English</option>
        </select>
      </label>
      <PendingButton label="Créer le brouillon" pendingLabel="Création du brouillon…" />
    </form>
  </main>
}
