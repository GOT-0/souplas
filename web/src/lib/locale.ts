export const languages = ['fr', 'ht', 'en'] as const

export type Language = (typeof languages)[number]

export function isLanguage(value: string): value is Language {
  return languages.includes(value as Language)
}

export const copy: Record<Language, {
  home: string
  recent: string
  more: string
  read: string
  back: string
  published: string
  comments: string
  noComments: string
  commentsUnavailable: string
  noArticles: string
  noArticlesDescription: string
  unavailable: string
  unavailableDescription: string
  retry: string
  previous: string
  next: string
  notFound: string
  notFoundDescription: string
}> = {
  fr: {
    home: 'Accueil', recent: 'Articles récents', more: 'Autres articles',
    read: 'Lire l’article', back: 'Retour à l’accueil', published: 'Publié le',
    comments: 'Commentaires approuvés', noComments: 'Aucun commentaire pour le moment.',
    commentsUnavailable: 'Les commentaires sont momentanément indisponibles.',
    noArticles: 'Aucun article publié pour le moment',
    noArticlesDescription: 'Les nouvelles publications apparaîtront ici.',
    unavailable: 'Les articles sont momentanément indisponibles',
    unavailableDescription: 'Réessayez dans quelques instants.', retry: 'Réessayer',
    previous: 'Articles plus récents', next: 'Articles plus anciens',
    notFound: 'Page introuvable', notFoundDescription: 'Cet article n’est pas disponible dans cette langue.',
  },
  ht: {
    home: 'Akèy', recent: 'Atik resan', more: 'Lòt atik',
    read: 'Li atik la', back: 'Retounen nan akèy', published: 'Pibliye',
    comments: 'Kòmantè ki apwouve', noComments: 'Pa gen kòmantè pou kounye a.',
    commentsUnavailable: 'Kòmantè yo pa disponib pou yon ti tan.',
    noArticles: 'Pa gen atik ki pibliye pou kounye a',
    noArticlesDescription: 'Nouvo atik yo ap parèt isit la.',
    unavailable: 'Atik yo pa disponib pou yon ti tan',
    unavailableDescription: 'Tanpri eseye ankò talè.', retry: 'Eseye ankò',
    previous: 'Atik ki pi resan', next: 'Atik ki pi ansyen',
    notFound: 'Paj la pa jwenn', notFoundDescription: 'Atik sa a pa disponib nan lang sa a.',
  },
  en: {
    home: 'Home', recent: 'Recent articles', more: 'More articles',
    read: 'Read the article', back: 'Back to home', published: 'Published',
    comments: 'Approved comments', noComments: 'No comments yet.',
    commentsUnavailable: 'Comments are temporarily unavailable.',
    noArticles: 'No articles have been published yet',
    noArticlesDescription: 'New publications will appear here.',
    unavailable: 'Articles are temporarily unavailable',
    unavailableDescription: 'Please try again shortly.', retry: 'Try again',
    previous: 'Newer articles', next: 'Older articles',
    notFound: 'Page not found', notFoundDescription: 'This article is not available in this language.',
  },
}

const dateLocales: Record<Language, string> = { fr: 'fr-FR', ht: 'fr-HT', en: 'en-US' }

export function formatDate(value: string, language: Language): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  return new Intl.DateTimeFormat(dateLocales[language], { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'America/Port-au-Prince' }).format(date)
}

export function formatPublicationDate(value: string, language: Language): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  return new Intl.DateTimeFormat(dateLocales[language], { day: 'numeric', month: 'long', year: 'numeric', hour: '2-digit', minute: '2-digit', timeZone: 'America/Port-au-Prince', timeZoneName: 'short' }).format(date)
}
