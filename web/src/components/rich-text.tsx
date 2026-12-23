import { Fragment, type ReactNode } from 'react'
import { safeLink, type EditorialMedia, type RichDocument, type RichNode } from '@/lib/rich-text'

export function RichText({ document, text = '', media = [], mediaBase }: { document?: RichDocument | null; text?: string; media?: EditorialMedia[]; mediaBase?: string }) {
  function render(node: RichNode, key: number): ReactNode {
    if (node.type === 'text') {
      let value: ReactNode = node.text ?? ''
      for (const mark of node.marks ?? []) {
        if (mark.type === 'bold') value = <strong>{value}</strong>
        else if (mark.type === 'italic') value = <em>{value}</em>
        else if (mark.type === 'underline') value = <u>{value}</u>
        else if (mark.type === 'link' && mark.attrs?.href && safeLink(mark.attrs.href)) value = <a href={mark.attrs.href} rel="noopener noreferrer nofollow" target="_blank">{value}</a>
      }
      return <Fragment key={key}>{value}</Fragment>
    }
    const children = node.content?.map(render)
    switch (node.type) {
      case 'paragraph': return <p key={key}>{children ?? <br />}</p>
      case 'heading': return node.attrs?.level === 3 ? <h3 key={key}>{children}</h3> : <h2 key={key}>{children}</h2>
      case 'hardBreak': return <br key={key} />
      case 'bulletList': return <ul key={key}>{children}</ul>
      case 'orderedList': return <ol key={key} start={Number(node.attrs?.start ?? 1)}>{children}</ol>
      case 'listItem': return <li key={key}>{children}</li>
      case 'blockquote': return <blockquote key={key}>{children}</blockquote>
      case 'table': return <div className="rich-table-wrap" key={key}><table><tbody>{children}</tbody></table></div>
      case 'tableRow': return <tr key={key}>{children}</tr>
      case 'tableCell': return <td key={key} colSpan={Number(node.attrs?.colspan ?? 1)} rowSpan={Number(node.attrs?.rowspan ?? 1)}>{children}</td>
      case 'tableHeader': return <th key={key} scope="col" colSpan={Number(node.attrs?.colspan ?? 1)} rowSpan={Number(node.attrs?.rowspan ?? 1)}>{children}</th>
      case 'image': {
        const id = String(node.attrs?.media_id ?? '')
        if (!/^[0-9a-f-]{36}$/i.test(id)) return null
        const item = media.find(item => item.media_id === id)
        if (!item) return null
        const src = mediaBase ? `${mediaBase}/${id}` : `/api/v1/media/${id}/content`
        return <figure className="article-media" key={key}><img src={src} alt={String(node.attrs?.alt ?? item.alt_text)} width={item.width} height={item.height} loading="lazy" /><figcaption>{[node.attrs?.caption, item.credit].filter(Boolean).map(String).join(' · ')}</figcaption></figure>
      }
      default: return null
    }
  }
  return <div className="rich-text">{document ? document.content.map(render) : text.split(/\n\s*\n/).filter(Boolean).map((p, i) => <p key={i} style={{ whiteSpace: 'pre-wrap' }}>{p}</p>)}</div>
}
