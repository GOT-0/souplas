import type { Metadata } from 'next'
import Link from 'next/link'
import { notFound } from 'next/navigation'
import { PageViewTracker } from '@/components/analytics-tracker'
import { publicApiOrigin } from '@/lib/advertising'

import { copy, formatDate, isLanguage, type Language } from '@/lib/locale'
import { listPublications } from '@/lib/publications'

export const dynamic = 'force-dynamic'

const labels: Record<Language, { title: string; intro: string; choose: string; open: string; empty: string; account: string; accountDescription: string; login: string; previous: string; next: string }> = {
  fr: { title: 'La conversation continue.', intro: 'Les commentaires se lisent sous chaque article publié. Choisissez un sujet pour découvrir la discussion et y participer.', choose: 'Discussions récentes', open: 'Lire et commenter', empty: 'Aucun article publié pour le moment. Les discussions apparaîtront avec les premières publications.', account: 'Vos contributions', accountDescription: 'Retrouvez vos commentaires et suivez leur modération dans votre espace lecteur.', login: 'Accéder à mes commentaires', previous: 'Articles plus récents', next: 'Articles plus anciens' },
  ht: { title: 'Konvèsasyon an ap kontinye.', intro: 'Ou ka li kòmantè yo anba chak atik ki pibliye. Chwazi yon sijè pou wè diskisyon an epi patisipe.', choose: 'Dènye diskisyon yo', open: 'Li epi fè kòmantè', empty: 'Pa gen atik ki pibliye pou kounye a. Diskisyon yo ap parèt ak premye atik yo.', account: 'Sa ou ekri', accountDescription: 'Jwenn kòmantè ou yo epi swiv moderasyon yo nan espas lektè ou.', login: 'Ale nan kòmantè mwen yo', previous: 'Atik ki pi resan', next: 'Atik ki pi ansyen' },
  en: { title: 'Keep the conversation going.', intro: 'Comments live below each published article. Choose a story to read the discussion and join in.', choose: 'Recent discussions', open: 'Read and comment', empty: 'No articles have been published yet. Discussions will appear with the first stories.', account: 'Your contributions', accountDescription: 'Find your comments and follow their moderation in your reader account.', login: 'Go to my comments', previous: 'Newer articles', next: 'Older articles' },
}

export async function generateMetadata({ params }: { params: Promise<{ lang: string }> }): Promise<Metadata> {
  const { lang } = await params
  return isLanguage(lang) ? { title: lang === 'en' ? 'Comments' : lang === 'ht' ? 'Kòmantè' : 'Commentaires' } : {}
}

export default async function CommentsPage({ params, searchParams }: { params: Promise<{ lang: string }>; searchParams: Promise<{ page?: string }> }) {
  const { lang } = await params
  if (!isLanguage(lang)) notFound()
  const { page: rawPage } = await searchParams
  const page = /^(?:[1-9][0-9]{0,3})$/.test(rawPage ?? '') ? Number(rawPage) : 1
  const articles = await listPublications(lang, (page - 1) * 10)
  const text = labels[lang]
  return <main className="discussion-page">
    <PageViewTracker pageType="comments" pageKey="comments" language={lang} apiOrigin={publicApiOrigin()} />
    <div className="discussion-intro"><Link href={`/${lang}`} className="back-link">← {copy[lang].back}</Link><h1>{text.title}</h1><p>{text.intro}</p></div>
    <div className="discussion-layout"><section aria-labelledby="discussion-heading"><h2 id="discussion-heading">{text.choose}</h2>
      {articles.length ? <ol className="discussion-list">{articles.slice(0, 10).map(article => <li key={article.id}><Link href={`/${lang}/articles/${encodeURIComponent(article.slug)}#comments-heading`}><span><time dateTime={article.published_at}>{formatDate(article.published_at, lang)}</time><strong>{article.title}</strong><span>{article.excerpt}</span></span><span className="discussion-list__action">{text.open} ↗</span></Link></li>)}</ol> : <p className="discussion-empty">{text.empty}</p>}
      <nav className="discussion-pagination" aria-label="Pagination des discussions">{page > 1 ? <Link href={`/${lang}/commentaires?page=${page - 1}`}>← {text.previous}</Link> : <span />}{articles.length > 10 ? <Link href={`/${lang}/commentaires?page=${page + 1}`}>{text.next} →</Link> : null}</nav>
    </section><aside className="discussion-account"><h2>{text.account}</h2><p>{text.accountDescription}</p><Link href="/compte/commentaires">{text.login} ↗</Link></aside></div>
  </main>
}
