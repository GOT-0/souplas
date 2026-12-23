import type { Language } from './locale'

export const institutionalSlugs = ['a-propos', 'contact', 'mentions-legales', 'confidentialite'] as const
export type InstitutionalSlug = (typeof institutionalSlugs)[number]

export function isInstitutionalSlug(value: string): value is InstitutionalSlug {
  return institutionalSlugs.includes(value as InstitutionalSlug)
}

export const institutionalLabels: Record<Language, Record<InstitutionalSlug, string>> = {
  fr: { 'a-propos': 'À propos', contact: 'Contact', 'mentions-legales': 'Mentions légales', confidentialite: 'Politique de confidentialité' },
  ht: { 'a-propos': 'Kiyès nou ye', contact: 'Kontak', 'mentions-legales': 'Avi legal', confidentialite: 'Règleman konfidansyalite' },
  en: { 'a-propos': 'About us', contact: 'Contact', 'mentions-legales': 'Legal notice', confidentialite: 'Privacy policy' },
}

export const institutionalIntros: Record<InstitutionalSlug, string> = {
  'a-propos': 'Un média de proximité pour comprendre l’actualité régionale et nationale.',
  contact: 'Écrivez à la rédaction, signalez une erreur ou proposez une information.',
  'mentions-legales': 'Informations relatives à l’édition, à l’hébergement et à l’utilisation de ce site.',
  confidentialite: 'Comment SouPlas collecte, utilise et protège les données personnelles.',
}

export type InstitutionalSection = { heading: string; paragraphs: string[] }

export const institutionalSections: Record<InstitutionalSlug, InstitutionalSection[]> = {
  'a-propos': [
    { heading: 'Notre mission', paragraphs: ['SouPlas est un média généraliste en ligne. Chaque jour, nous publions une information fiable, vérifiée et accessible sur l’actualité régionale et nationale, afin de donner à chacun les clés pour comprendre ce qui se passe près de lui et dans le pays.'] },
    { heading: 'Notre approche', paragraphs: ['Notre production est quotidienne et variée : articles, brèves, reportages, interviews, dossiers et formats visuels. Une équipe éditoriale s’appuie sur un réseau de reporters présents sur le terrain, et chaque contenu suit un circuit de validation avant publication.', 'Nous sommes présents là où se trouve notre public : sur le site, sur Facebook, Instagram et X (Twitter), ainsi que par newsletter.'] },
    { heading: 'Nos valeurs', paragraphs: ['Exactitude, indépendance, pluralisme, responsabilité et respect du public comme des personnes citées guident notre travail. Nous distinguons clairement l’information de l’opinion et corrigeons publiquement toute erreur avérée.'] },
  ],
  contact: [
    { heading: 'Écrire à la rédaction', paragraphs: ['Le formulaire de contact transmet votre message à la file privée de la rédaction. Vous pouvez poser une question, proposer une information ou demander une correction.'] },
    { heading: 'Signaler une erreur', paragraphs: ['Si vous constatez une inexactitude dans l’un de nos contenus, indiquez le titre de l’article et le passage concerné. Toute erreur avérée est corrigée et, lorsqu’elle est significative, la correction est mentionnée publiquement.'] },
    { heading: 'Transmettre une information', paragraphs: ['Vous détenez une information ou un témoignage d’intérêt public ? Contactez la rédaction. SouPlas protège la confidentialité des sources qui la demandent.'] },
    { heading: 'Partenariats, publicité et presse', paragraphs: ['Pour toute demande de partenariat, de collaboration éditoriale ou de communication commerciale, contactez-nous. Les organisations souhaitant diffuser un communiqué peuvent l’adresser à la rédaction, qui reste seule juge de sa publication.'] },
    { heading: 'Nous suivre', paragraphs: ['SouPlas est présent sur Facebook, Instagram et X (Twitter). Vous pouvez également vous abonner à notre newsletter depuis le site pour recevoir l’essentiel de l’actualité.'] },
  ],
  'mentions-legales': [
    { heading: 'Éditeur et direction de la publication', paragraphs: ['Le site SouPlas est édité par SouPlas, média généraliste en ligne. Le directeur de publication est Olcème EXILUS.'] },
    { heading: 'Hébergement', paragraphs: ['Les coordonnées de l’hébergeur seront indiquées dès leur confirmation.'] },
    { heading: 'Propriété intellectuelle', paragraphs: ['L’ensemble des contenus publiés sur le site (articles, photographies, vidéos, infographies, logos, charte graphique, structure et bases de données) est protégé par le droit de la propriété intellectuelle et appartient à SouPlas ou à ses auteurs, sauf mention contraire. Toute reproduction, représentation, modification ou diffusion, totale ou partielle, sans autorisation écrite préalable est interdite. Les courtes citations accompagnées du nom du média et d’un lien vers l’article d’origine sont tolérées dans le respect du droit de citation.'] },
    { heading: 'Responsabilité', paragraphs: ['SouPlas met tout en œuvre pour offrir une information exacte et à jour, mais ne peut garantir l’absence totale d’erreurs ou d’omissions. Les informations publiées ont une vocation informative et ne constituent ni un conseil juridique, médical ni financier.', 'SouPlas ne saurait être tenu responsable des dommages résultant de l’accès au site, de son indisponibilité temporaire ou du contenu de sites tiers vers lesquels il renvoie. Les opinions exprimées dans les tribunes et chroniques engagent leurs seuls auteurs.'] },
    { heading: 'Données personnelles et droit applicable', paragraphs: ['Le traitement des données personnelles est décrit dans notre Politique de confidentialité. Les présentes mentions légales sont régies par le droit haïtien. En cas de litige, et à défaut de résolution amiable, les tribunaux compétents de Port-au-Prince seront seuls compétents.'] },
  ],
  confidentialite: [
    { heading: 'Responsable du traitement et données collectées', paragraphs: ['Les données personnelles collectées sur le site SouPlas sont traitées par SouPlas, représenté par son directeur de publication. Nous collectons les informations que vous nous transmettez volontairement (adresse électronique pour la newsletter, informations du compte lecteur, pseudonyme et contenu des commentaires, nom, email, objet, message et référence éventuelle d’un article transmis par le formulaire de contact), ainsi que les données techniques nécessaires au fonctionnement et à la sécurité du site. Les affichages des pages publiques et des articles, ainsi que les interactions avec les annonces, sont comptabilisés sous forme de totaux sans identifier les visiteurs.'] },
    { heading: 'Finalités et partage', paragraphs: ['Ces données servent à envoyer la newsletter, répondre à vos messages, mesurer l’audience, améliorer nos contenus, assurer la sécurité du site et respecter nos obligations légales. SouPlas ne vend ni ne loue vos données : elles ne sont communiquées qu’à nos prestataires techniques (hébergement, envoi de newsletter, mesure d’audience), dans la limite du nécessaire, ou aux autorités lorsque la loi l’exige.'] },
    { heading: 'Cookies et services tiers', paragraphs: ['Le site utilise des cookies nécessaires aux sessions des comptes et aux interactions des lecteurs. Il peut intégrer des contenus de réseaux sociaux (Facebook, Instagram, X, YouTube), qui déposent alors leurs propres cookies selon leurs politiques. Vous pouvez refuser ou supprimer les cookies depuis les paramètres de votre navigateur.'] },
    { heading: 'Protection des sources', paragraphs: ['SouPlas s’engage à protéger la confidentialité des sources qui en font la demande, conformément à l’éthique journalistique et à la législation applicable.'] },
    { heading: 'Conservation, sécurité et droits', paragraphs: ['Les données de newsletter sont conservées jusqu’à votre désinscription, et les messages le temps nécessaire à leur traitement. La durée maximale de conservation des données de navigation sera précisée après confirmation. Nous appliquons des mesures techniques et organisationnelles raisonnables pour les protéger, sans pouvoir garantir une sécurité absolue.', 'Vous pouvez demander à tout moment l’accès, la rectification ou la suppression de vos données, vous opposer à leur traitement ou retirer votre consentement. Chaque newsletter comporte un lien de désinscription.'] },
    { heading: 'Mineurs, liens externes et modifications', paragraphs: ['Le site s’adresse à un public général et ne collecte pas sciemment de données d’enfants de moins de 15 ans. Nous ne sommes pas responsables des pratiques de confidentialité des sites tiers vers lesquels le site renvoie. Cette politique peut être mise à jour ; sa date de dernière modification figure en tête de page et les changements importants seront signalés sur le site.'] },
  ],
}
