import Link from 'next/link'
import { has, type Me } from '@/lib/private-api'

export function PublicationViews({ me }: { me: Me }) {
  return <nav aria-label="Files de travail" className="inline-form">
    <Link className="secondary-button" href="/redaction/publications?mine=true">Mes articles</Link>
    <Link className="secondary-button" href="/redaction/publications?status=changes_requested">À corriger</Link>
    {has(me, 'publications.review') && <Link className="secondary-button" href="/redaction/publications?status=submitted">À examiner</Link>}
    {has(me, 'translations.read_assigned') && <Link className="secondary-button" href="/redaction/traductions">Traductions attribuées</Link>}
    {has(me, 'publications.publish') && <Link className="secondary-button" href="/redaction/publications?status=approved">Prêts à publier</Link>}
    <Link className="secondary-button" href="/redaction/publications?live=true">En ligne</Link>
    <Link className="secondary-button" href="/redaction/publications?status=rejected">Refusés</Link>
  </nav>
}
