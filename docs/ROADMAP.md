# Feuille de route MVP

| Etape | Domaine | Resultat attendu |
|---|---|---|
| 1 | Identites et RBAC | Comptes, profils, roles, permissions |
| 2 | Authentification | Inscription, connexion, verification, MFA interne |
| 3 | Reporters | Propositions, rapports, sources, affectations |
| 4 | Publications | Langues, slugs et revisions |
| 5 | Validation editoriale | Relecture independante, mise en ligne et retrait |
| 6 | Medias | Bibliotheque d'images et associations versionnees |
| 7 | Communaute | Commentaires, signalements, moderation |
| 8 | Diffusion | Newsletter et emails de confirmation |
| 9 | Pilotage | Publicite, statistiques et audit |

## Etat du socle

- Infrastructure : connexion PostgreSQL, migration et endpoints de sante verifies.
- Identites et RBAC : six tables, catalogue initial, controle des droits et
  attribution/revocation transactionnelles avec conservation de l'historique.
- Authentification : inscription, verification email reportee, activation manuelle
  par administrateur (migration `0011_manual_account_activation`), connexion, sessions
  renouvelables et revocables, reinitialisation du mot de passe, MFA interne,
  provisionnement local du premier administrateur et routes protegees par RBAC.
  L'envoi des emails necessite la configuration SMTP de l'operateur.
- Reporters et rapports : propositions, decisions et affectations historisees,
  rapports avec sources, versions conservees, examen des rapports, RBAC et MFA.
  Migration `0004_reporters_reports` appliquee.
- Publications multilingues et revisions : brouillons issus de rapports acceptes,
  variantes fr/ht/en, slugs uniques par langue, instantanes complets, restauration
  historisee et audit protege. Migration `0005_publications_revisions` appliquee.
- Validation editoriale et API publique : decisions independantes, approbation,
  publication de l'instantane approuve, corrections et retrait, migration `0006_editorial_workflow`.
- Medias : imports JPEG/PNG/WebP prives, normalisation, droits, credits, legendes,
  associations aux revisions et acces public apres publication, migration `0007_media`.
- Commentaires et moderation : validation avant publication, reponses, signalements,
  decisions independantes et audit immuable, migration `0008_community`.
- Newsletter : abonnements avec confirmation, desabonnement, campagnes par langue,
  validation independante et file SMTP chiffree, migration `0009_newsletter`.
- Publicite, statistiques et audit : annonces programmees avec validation
  independante, mesures anonymes par version et jour, consultation unifiee des
  historiques, migration `0010_operations`.

Les neuf etapes du socle API sont implementees.

Le premier lot de l'interface web publique est en place : accueil et lecture
d'articles publies dans les trois langues, medias, commentaires approuves et
gestion des pages introuvables. Les interfaces de compte et de redaction sont
egalement en place : inscription avec attente d'activation, connexion, MFA,
propositions, rapports, publications, medias, gestion des comptes et roles,
moderation, indicateurs et audit. Les parcours email restent reportes.
Ces interfaces utilisent l'API et son RBAC.

Restent a construire dans l'interface : participation des lecteurs,
abonnement newsletter, vues avancees des revisions et de l'audit, publicite et
statistiques, recherche, SEO avance et mise en production.

Plan des pages publiques : [PAGES_PUBLIQUES.md](PAGES_PUBLIQUES.md).
Comptes et redaction : [INTERFACES_PRIVEES.md](INTERFACES_PRIVEES.md).

Details et commandes de verification : [RBAC.md](RBAC.md).
Parcours et configuration : [AUTHENTICATION.md](AUTHENTICATION.md).
Reporters, sources et affectations : [REPORTING.md](REPORTING.md).
Publications multilingues et revisions : [EDITORIAL.md](EDITORIAL.md).
Medias et stockage : [MEDIA.md](MEDIA.md).
Commentaires et moderation : [COMMUNITY.md](COMMUNITY.md).
Newsletter et envoi SMTP : [NEWSLETTER.md](NEWSLETTER.md).


Publicite, compteurs et audit : [OPERATIONS.md](OPERATIONS.md).
