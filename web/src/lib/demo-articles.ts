import 'server-only'

import type { Language } from './locale'
import type { Publication, PublicMedia } from './publications'

const slugs = ['lavi-nan-mache', 'jenn-yo-ap-kreye', 'lavi-bode-lame', 'nouvo-espas-pou-aprann', 'kilti-nan-lari', 'lavni-kot-yo', 'fanm-ki-ap-antreprann', 'vwa-katye-yo', 'yon-jounen-nan-vil-la', 'pataje-konesans']
const photos = ['mache.png', 'jen.png', 'kot.png', 'jen.png', 'mache.png', 'kot.png', 'mache.png', 'jen.png', 'kot.png', 'jen.png']

const headlines: Record<Language, string[]> = {
  ht: ['Lavi nan mache a: kote katye a rankontre chak maten', 'Jèn yo ap kreye nouvo chemen pou aprann ansanm', 'Bò lanmè a, yon vil ap reflechi sou demen', 'Yon espas pou aprann, pataje lide epi bati pwojè', 'Kilti k ap viv nan lari ak nan lavi chak jou', 'Kijan kominote bò kòt yo imajine lavni yo', 'Fanm k ap fè ti biznis yo grandi chak jou', 'Vwa katye yo: istwa moun ki sou teren an', 'Yon jounen òdinè ki montre fòs lavi nan vil la', 'Pataje konesans pou ouvri plis pòt'],
  fr: ['Au marché, le quartier se retrouve chaque matin', 'Des jeunes inventent de nouvelles façons d’apprendre ensemble', 'Au bord de la mer, une ville pense à demain', 'Un lieu pour apprendre, partager et construire des projets', 'La culture vit dans les rues et au quotidien', 'Comment les communautés côtières imaginent leur avenir', 'Des entrepreneuses font grandir leurs activités', 'Voix de quartier : des histoires venues du terrain', 'Une journée ordinaire révèle l’énergie de la ville', 'Partager les savoirs pour ouvrir plus de portes'],
  en: ['At the market, neighbors meet each morning', 'Young people find new ways to learn together', 'By the sea, a town looks toward tomorrow', 'A space to learn, share ideas and build projects', 'Culture comes alive in the streets', 'How coastal communities imagine their future', 'Women entrepreneurs grow their local businesses', 'Neighborhood voices: stories from the ground', 'An ordinary day reveals the city’s energy', 'Sharing knowledge opens more doors'],
}

const descriptions: Record<Language, string[]> = {
  ht: ['Nan yon mache ki chaje ak koulè, machann ak kliyan pataje plis pase machandiz: yo fè lavi kominote a avanse.', 'Yon gwoup jèn mete tèt yo ansanm pou pataje sa yo konnen epi ede lòt moun devlope kapasite yo.', 'Ant lanmè ak mòn, moun yo ap pale sou sa yo ta renmen wè pou kominote yo nan ane k ap vini yo.'],
  fr: ['Dans un marché plein de couleurs, vendeurs et clients partagent bien plus que des produits : ils font vivre leur quartier.', 'Un groupe de jeunes met ses idées en commun pour apprendre et aider d’autres personnes à développer leurs compétences.', 'Entre mer et montagnes, les habitants parlent de ce qu’ils souhaitent pour leur communauté dans les années à venir.'],
  en: ['In a colorful market, vendors and neighbors share more than goods: they keep community life moving.', 'A group of young people shares ideas, learns together and helps others build new skills.', 'Between sea and mountains, residents talk about what they hope for their community in the years ahead.'],
}

const demoBody: Record<Language, string[]> = {
  ht: ['Tèks sa a se yon egzanp pou montre kijan yon atik SouPlas ap parèt sou sit la. Moun, sitiyasyon ak evènman ki dekri isit la pa reprezante yon repòtaj reyèl.', 'Nan yon piblikasyon reyèl, repòtè a ap prezante sa li obsève, mete vwa moun ki konsène yo, epi bay kontèks ki nesesè pou konprann sijè a.', 'Foto yo sèvi sèlman pou teste prezantasyon paj la. Lè atik reyèl yo ap pibliye, imaj, lejand ak kredi yo ap soti nan bibliyotèk medya SouPlas la.'],
  fr: ['Ce texte est un exemple destiné à montrer la présentation d’un article SouPlas. Les personnes, situations et événements décrits ici ne constituent pas un reportage réel.', 'Dans une publication réelle, le reporter présentera ses observations, les voix des personnes concernées et le contexte nécessaire pour comprendre le sujet.', 'Ces photos servent uniquement à tester la mise en page. Les images, légendes et crédits des vrais articles proviendront de la médiathèque SouPlas.'],
  en: ['This sample text shows how a SouPlas article will appear on the site. The people, situations and events described here are not a real news report.', 'In a real publication, the reporter will share observations, the voices of those involved and the context readers need to understand the subject.', 'These photos are only for layout testing. Images, captions and credits for real articles will come from the SouPlas media library.'],
}

function media(index: number, language: Language): PublicMedia {
  const alt = { ht: 'Foto demonstrasyon pou aperçu atik la', fr: 'Photo de démonstration pour l’aperçu de l’article', en: 'Demonstration photo for the article preview' }[language]
  return { media_id: `demo-${index + 1}`, is_cover: true, position: 0, alt_text: alt, caption: null, credit: 'Illustration générée pour l’aperçu SouPlas', license: 'Démo', width: 1672, height: 941, url: `/demo/${photos[index]}` }
}

export function demoArticles(language: Language): Publication[] {
  return slugs.map((slug, index) => {
    const excerpt = descriptions[language][index % 3]
    return {
      id: `demo-${index + 1}`,
      language,
      slug,
      title: headlines[language][index],
      excerpt,
      body: [excerpt, ...demoBody[language]].join('\n\n'),
      published_at: new Date(Date.UTC(2026, 10, 17 - index, 12)).toISOString(),
      media: [media(index, language)],
    }
  })
}

export function demoArticle(language: Language, slug: string): Publication | null {
  return demoArticles(language).find((article) => article.slug === slug) ?? null
}
