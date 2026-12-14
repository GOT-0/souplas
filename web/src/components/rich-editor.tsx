'use client'

import { useEffect, useMemo, useState } from 'react'
import { Node, type JSONContent } from '@tiptap/core'
import { EditorContent, useEditor } from '@tiptap/react'
import StarterKit from '@tiptap/starter-kit'
import { TableKit } from '@tiptap/extension-table'
import { safeLink, type EditorialMedia, type RichDocument } from '@/lib/rich-text'

export function RichEditor({ label, value, onChange, media = [], mediaBase = '/api/v1/media/preview', simple = false, resetKey = 0 }: {
  label: string; value: RichDocument; onChange: (value: RichDocument) => void; media?: (EditorialMedia & { title?: string })[]; mediaBase?: string; simple?: boolean; resetKey?: number
}) {
  const [link, setLink] = useState('')
  const [linkOpen, setLinkOpen] = useState(false)
  const [mediaId, setMediaId] = useState('')
  const [alt, setAlt] = useState('')
  const [caption, setCaption] = useState('')
  const [error, setError] = useState('')
  const extensions = useMemo(() => {
    const LibraryImage = Node.create({
      name: 'image', group: 'block', atom: true, draggable: true,
      addAttributes: () => ({
        media_id: { default: null, parseHTML: element => element.getAttribute('data-media-id') },
        alt: { default: '', parseHTML: element => element.getAttribute('data-alt') ?? '' },
        caption: { default: '', parseHTML: element => element.getAttribute('data-caption') ?? '' },
      }),
      parseHTML: () => [{ tag: 'figure[data-media-id]' }],
      renderHTML: ({ node }) => {
        const id = String(node.attrs.media_id ?? '')
        const item = media.find(m => m.media_id === id)
        return ['figure', { 'data-media-id': id, 'data-alt': node.attrs.alt, 'data-caption': node.attrs.caption },
          ['img', { src: item ? `${mediaBase}/${id}` : undefined, alt: node.attrs.alt }],
          ['figcaption', {}, [node.attrs.caption, item?.credit].filter(Boolean).join(' · ')]]
      },
    })
    return [StarterKit.configure({ code: false, codeBlock: false, horizontalRule: false, strike: false, heading: simple ? false : { levels: [2, 3] }, link: { openOnClick: false, autolink: false, linkOnPaste: false, isAllowedUri: url => safeLink(url) } }), ...(simple ? [] : [TableKit.configure({ table: { resizable: false } }), LibraryImage])]
  }, [media, mediaBase, simple])
  const editor = useEditor({
    extensions, content: value as JSONContent, immediatelyRender: false,
    editorProps: {
      attributes: { role: 'textbox', 'aria-label': label, 'aria-multiline': 'true', class: 'rich-editor__surface' },
      transformPastedHTML: html => {
        const parsed = new DOMParser().parseFromString(html, 'text/html')
        parsed.querySelectorAll('script,style,iframe,object,embed,svg,math,link,meta,img,video,audio,source,form,input').forEach(node => node.remove())
        parsed.querySelectorAll('*').forEach(element => {
          for (const attr of [...element.attributes]) if (!['href', 'colspan', 'rowspan'].includes(attr.name)) element.removeAttribute(attr.name)
          if (element.hasAttribute('href') && !safeLink(element.getAttribute('href') ?? '')) element.removeAttribute('href')
        })
        return parsed.body.innerHTML
      },
    },
    onUpdate: ({ editor }) => onChange(editor.getJSON() as RichDocument),
  })
  useEffect(() => {
    editor?.commands.setContent(value as JSONContent, { emitUpdate: false })
    // Content is reset only for explicit recovery or server reload, never while typing.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [editor, resetKey])
  if (!editor) return <p>Chargement de l’éditeur…</p>
  const button = (text: string, action: () => void, active = false) => <button type="button" aria-pressed={active} onClick={action}>{text}</button>
  return <div className="rich-editor">
    <p className="rich-editor__label">{label}</p>
    <div className="rich-editor__toolbar" role="group" aria-label={`Mise en forme : ${label}`}>
      {button('Paragraphe', () => { editor.chain().focus().setParagraph().run() })}
      {!simple && <>{button('Titre 2', () => { editor.chain().focus().toggleHeading({ level: 2 }).run() })}{button('Titre 3', () => { editor.chain().focus().toggleHeading({ level: 3 }).run() })}</>}
      {button('Gras', () => { editor.chain().focus().toggleBold().run() }, editor.isActive('bold'))}
      {button('Italique', () => { editor.chain().focus().toggleItalic().run() }, editor.isActive('italic'))}
      {button('Souligné', () => { editor.chain().focus().toggleUnderline().run() }, editor.isActive('underline'))}
      {button('Liste à puces', () => { editor.chain().focus().toggleBulletList().run() })}
      {button('Liste numérotée', () => { editor.chain().focus().toggleOrderedList().run() })}
      {button('Citation', () => { editor.chain().focus().toggleBlockquote().run() })}
      {button('Lien', () => setLinkOpen(!linkOpen))}
      {button('Annuler', () => { editor.chain().focus().undo().run() })}
      {button('Rétablir', () => { editor.chain().focus().redo().run() })}
      {!simple && <>{button('Tableau 2 × 2', () => { editor.chain().focus().insertTable({ rows: 2, cols: 2, withHeaderRow: true }).run() })}{button('Ajouter une ligne', () => { editor.chain().focus().addRowAfter().run() })}{button('Ajouter une colonne', () => { editor.chain().focus().addColumnAfter().run() })}{button('Supprimer le tableau', () => { editor.chain().focus().deleteTable().run() })}</>}
    </div>
    {linkOpen && <div className="rich-editor__insert"><label>Adresse du lien<input type="url" value={link} onChange={e => setLink(e.target.value)} placeholder="https://…" /></label><button type="button" onClick={() => { if (!safeLink(link)) { setError('Indiquez un lien HTTP ou HTTPS valide.'); return } editor.chain().focus().extendMarkRange('link').setLink({ href: link }).run(); setError(''); setLinkOpen(false) }}>Appliquer le lien</button><button type="button" onClick={() => { editor.chain().focus().unsetLink().run(); setLinkOpen(false) }}>Retirer le lien</button></div>}
    <EditorContent editor={editor} />
    {!simple && media.some(m => !m.is_cover) && <details className="rich-editor__insert"><summary>Insérer une image de la médiathèque</summary>
      <label>Image<select value={mediaId} onChange={e => { setMediaId(e.target.value); const item = media.find(m => m.media_id === e.target.value); setAlt(item?.alt_text ?? item?.title ?? ''); setCaption(item?.caption ?? '') }}><option value="">Choisir une image</option>{media.filter(m => !m.is_cover).map(item => <option key={item.media_id} value={item.media_id}>{item.title ?? item.alt_text}</option>)}</select></label>
      <label>Alternative de l’image<input value={alt} onChange={e => setAlt(e.target.value)} maxLength={1000} /></label>
      <label>Légende de l’image<input value={caption} onChange={e => setCaption(e.target.value)} maxLength={2000} /></label>
      {mediaId && <p>Crédit : {media.find(m => m.media_id === mediaId)?.credit ?? 'Crédit de la médiathèque'}</p>}
      <button type="button" onClick={() => { if (!mediaId || !alt.trim()) { setError('Choisissez une image et renseignez son alternative.'); return } editor.chain().focus().insertContent({ type: 'image', attrs: { media_id: mediaId, alt: alt.trim(), caption } }).run(); setError('') }}>Insérer à la position du curseur</button>
    </details>}
    {error && <p role="alert">{error}</p>}
  </div>
}
