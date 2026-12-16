import Link from 'next/link'
import { has, type Me } from '@/lib/private-api'
import { requireMe } from '@/lib/workspace'
import { PageHead } from './workspace-ui'

const cards = [
  { permission: 'contact.read', href: '/redaction/contacts', label: 'Messages à la rédaction', description: 'Recevoir et traiter les messages et demandes de correction des lecteurs.', index: '08' },
  { permission: 'reporting.propose', href: '/redaction/propositions', label: 'Propositions', description: 'Soumettre des idées de sujets et suivre leur décision.', index: '01' },
  { permission: 'reporting.read_own', href: '/redaction/rapports', label: 'Rapports', description: 'Rédiger des enquêtes à partir des sujets acceptés.', index: '02' },
  { permission: 'publications.read', href: '/redaction/publications', label: 'Publications', description: 'Préparer les versions linguistiques, relire et publier.', index: '03' },
  { permission: 'translations.read_assigned', href: '/redaction/traductions', label: 'Traductions attribuées', description: 'Traduire depuis une version source approuvée et soumettre la langue.', index: '03B' },
  { permission: 'translations.read_assigned', href: '/redaction/notifications', label: 'Notifications internes', description: 'Suivre les attributions, validations et décisions éditoriales.', index: '03C' },
  { permission: 'media.read_own', href: '/redaction/medias', label: 'Médias', description: 'Ajouter les images et préparer leurs crédits.', index: '04' },
  { permission: 'newsletter.read', href: '/redaction/newsletter', label: 'Newsletter', description: 'Préparer et suivre les campagnes par langue.', index: '05' },
  { permission: 'advertising.read', href: '/redaction/publicite', label: 'Publicité', description: 'Préparer les annonces et leur calendrier de diffusion.', index: '06' },
  { permission: 'users.read', href: '/redaction/equipe', label: 'Équipe et rôles', description: 'Retrouver les comptes et gérer les accès autorisés.', index: '06' },
  { permission: 'analytics.read', href: '/redaction/administration', label: 'Administration', description: 'Consulter les indicateurs, modérer et suivre les actions.', index: '07' },
] as const

function visible(me: Me, permission: string): boolean {
  if (permission === 'reporting.read_own') return has(me, permission) || has(me, 'reporting.read_all')
  if (permission === 'media.read_own') return has(me, permission) || has(me, 'media.read_all')
  if (permission === 'analytics.read') return ['analytics.read', 'comments.moderate', 'audit.read', 'newsletter.subscribers.read'].some(item => has(me, item))
  return has(me, permission)
}

export default async function WorkspaceHome() {
  const me = await requireMe()
  return <main><PageHead action={has(me, 'publications.write') ? <Link className="primary-button" href="/redaction/publications/nouvelle">Nouvel article</Link> : undefined} section="Tableau de bord" title={`Bonjour, ${me.display_name}.`} description="Retrouvez les étapes de la rédaction. Chaque action est vérifiée par les permissions de votre compte." /><div className="dashboard-grid">{cards.filter(card => visible(me, card.permission)).map(card => <Link key={card.href} className="dashboard-card" href={card.href}><span className="card-index">{card.index} / SOUPLAS</span><h2>{card.label}</h2><p>{card.description}</p><span className="card-arrow">Explorer ↗</span></Link>)}</div></main>
}
