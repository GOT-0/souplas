# Dictionnaire de la structure de PostgreSQL

Les 43 tables suivantes sont decrites a partir des metadonnees SQLAlchemy de SouPlas, au niveau de `0010_operations`. Aucune donnee utilisateur, aucun secret de configuration ni aucun contenu stocke en base n a ete lu pour produire ce document. `alembic_version` est une table technique supplementaire geree par Alembic.

Les contraintes et index viennent des modeles. Les fonctions et triggers SQL supplementaires se lisent dans les migrations : ils ne sont pas tous representes dans `Base.metadata`. Les valeurs par defaut des colonnes sont declarees dans les fichiers source ; ce dictionnaire n expose pas de valeurs de lignes.

PK = cle primaire ; NULL = absence de valeur autorisee. Une cle etrangere composee s applique a la combinaison indiquee, pas separement a chaque colonne. `RESTRICT` refuse la suppression du parent reference ; `CASCADE` propage une suppression autorisee ; `SET NULL` efface la reference. Ces regles SQL sont distinctes des permissions de l API.

## advertising — 2 tables

Modeles : [src/souplas/models/advertising.py](../../src/souplas/models/advertising.py).

### advertising_campaigns

Classe `Advertisement` — ligne 21 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `id` | `UUID` | non | oui |
| `created_by` | `UUID` | non | — |
| `advertiser_name` | `VARCHAR(200)` | non | — |
| `headline` | `VARCHAR(200)` | non | — |
| `description` | `TEXT` | non | — |
| `destination_url` | `TEXT` | non | — |
| `language` | `VARCHAR(5)` | non | — |
| `placement` | `VARCHAR(20)` | non | — |
| `priority` | `INTEGER` | non | — |
| `media_id` | `UUID` | oui | — |
| `alt_text` | `VARCHAR(1000)` | oui | — |
| `starts_at` | `TIMESTAMP WITH TIME ZONE` | non | — |
| `ends_at` | `TIMESTAMP WITH TIME ZONE` | non | — |
| `status` | `VARCHAR(20)` | non | — |
| `version` | `INTEGER` | non | — |
| `activated_by` | `UUID` | oui | — |
| `activated_at` | `TIMESTAMP WITH TIME ZONE` | oui | — |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | non | — |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | non | — |

Relations et contraintes :

- CHECK : `(activated_by IS NULL) = (activated_at IS NULL) AND (status NOT IN ('active','paused') OR activated_by IS NOT NULL)`.
- CHECK : `(media_id IS NULL) = (alt_text IS NULL)`.
- CHECK : `activated_by IS NULL OR activated_by <> created_by`.
- CHECK : `language IN ('fr','ht','en')`.
- CHECK : `placement IN ('homepage','article','sidebar')`.
- CHECK : `ends_at > starts_at`.
- CHECK : `status IN ('draft','active','paused','archived')`.
- CHECK : `version > 0 AND priority BETWEEN 0 AND 100`.
- Cle etrangere `activated_by` → `users.id` ; suppression `RESTRICT`.
- Cle etrangere `created_by` → `users.id` ; suppression `RESTRICT`.
- Cle etrangere `media_id` → `media_assets.id` ; suppression `RESTRICT`.

Index declares :

- `ix_advertising_campaigns_activator` sur `activated_by`.
- `ix_advertising_campaigns_creator` sur `created_by`.
- `ix_advertising_campaigns_media` sur `media_id`.
- `ix_advertising_campaigns_public` sur `language, placement, starts_at, ends_at, priority` ; condition `status = 'active'`.

### advertising_events

Classe `AdvertisementEvent` — ligne 75 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `id` | `UUID` | non | oui |
| `advertisement_id` | `UUID` | non | — |
| `actor_id` | `UUID` | non | — |
| `version` | `INTEGER` | non | — |
| `action` | `VARCHAR(40)` | non | — |
| `details` | `JSONB` | non | — |
| `occurred_at` | `TIMESTAMP WITH TIME ZONE` | non | — |

Relations et contraintes :

- CHECK : `action IN ('advertisement.created','advertisement.updated','advertisement.activated','advertisement.paused','advertisement.archived')`.
- CHECK : `version > 0`.
- Cle etrangere `actor_id` → `users.id` ; suppression `RESTRICT`.
- Cle etrangere `advertisement_id` → `advertising_campaigns.id` ; suppression `RESTRICT`.
- UNIQUE : `advertisement_id, version`.

Index declares :

- `ix_advertising_events_actor` sur `actor_id`.
- `ix_advertising_events_audit_time` sur `occurred_at, id`.

## analytics — 2 tables

Modeles : [src/souplas/models/analytics.py](../../src/souplas/models/analytics.py).

### analytics_daily_counts

Classe `AnalyticsDailyCount` — ligne 60 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `id` | `UUID` | non | oui |
| `day` | `DATE` | non | — |
| `publication_id` | `UUID` | oui | — |
| `advertisement_id` | `UUID` | oui | — |
| `source_version` | `INTEGER` | non | — |
| `language` | `VARCHAR(5)` | non | — |
| `event` | `VARCHAR(30)` | non | — |
| `count` | `BIGINT` | non | — |

Relations et contraintes :

- CHECK : `(publication_id IS NOT NULL AND event = 'article.view') OR (advertisement_id IS NOT NULL AND event IN ('ad.impression','ad.click'))`.
- CHECK : `language IN ('fr','ht','en') AND source_version > 0 AND count > 0`.
- CHECK : `(publication_id IS NULL) <> (advertisement_id IS NULL)`.
- Cle etrangere `advertisement_id, source_version` → `advertising_events.advertisement_id, advertising_events.version` ; suppression `RESTRICT`.
- Cle etrangere `publication_id, source_version` → `editorial_revisions.publication_id, editorial_revisions.version` ; suppression `RESTRICT`.
- UNIQUE : `day, advertisement_id, source_version, language, event`.
- UNIQUE : `day, publication_id, source_version, language, event`.

Index declares :

- `ix_analytics_daily_advertisement` sur `advertisement_id, source_version`.
- `ix_analytics_daily_publication` sur `publication_id, source_version`.

### analytics_receipts

Classe `AnalyticsReceipt` — ligne 22 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `id` | `UUID` | non | oui |
| `token_hash` | `VARCHAR(64)` | non | — |
| `publication_id` | `UUID` | oui | — |
| `advertisement_id` | `UUID` | oui | — |
| `source_version` | `INTEGER` | non | — |
| `language` | `VARCHAR(5)` | non | — |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | non | — |
| `expires_at` | `TIMESTAMP WITH TIME ZONE` | non | — |
| `viewed` | `BOOLEAN` | non | — |
| `impressed` | `BOOLEAN` | non | — |
| `clicked` | `BOOLEAN` | non | — |

Relations et contraintes :

- CHECK : `(NOT viewed OR publication_id IS NOT NULL) AND (NOT impressed OR advertisement_id IS NOT NULL) AND (NOT clicked OR impressed)`.
- CHECK : `expires_at > created_at`.
- CHECK : `language IN ('fr','ht','en') AND source_version > 0`.
- CHECK : `(publication_id IS NULL) <> (advertisement_id IS NULL)`.
- Cle etrangere `advertisement_id, source_version` → `advertising_events.advertisement_id, advertising_events.version` ; suppression `RESTRICT`.
- Cle etrangere `publication_id, source_version` → `editorial_revisions.publication_id, editorial_revisions.version` ; suppression `RESTRICT`.
- UNIQUE : `token_hash`.

Index declares :

- `ix_analytics_receipts_advertisement` sur `advertisement_id, source_version`.
- `ix_analytics_receipts_expiry` sur `expires_at`.
- `ix_analytics_receipts_publication` sur `publication_id, source_version`.

## auth — 7 tables

Modeles : [src/souplas/models/auth.py](../../src/souplas/models/auth.py).

### auth_action_tokens

Classe `AuthActionToken` — ligne 41 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `id` | `UUID` | non | oui |
| `user_id` | `UUID` | non | — |
| `purpose` | `VARCHAR(30)` | non | — |
| `token_hash` | `VARCHAR(64)` | non | — |
| `expires_at` | `TIMESTAMP WITH TIME ZONE` | non | — |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | non | — |
| `used_at` | `TIMESTAMP WITH TIME ZONE` | oui | — |

Relations et contraintes :

- CHECK : `purpose IN ('verify_email', 'reset_password')`.
- Cle etrangere `user_id` → `users.id` ; suppression `RESTRICT`.
- UNIQUE : `token_hash`.

Index declares :

- `ix_auth_action_tokens_user_purpose` sur `user_id, purpose`.

### auth_events

Classe `AuthEvent` — ligne 91 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `id` | `UUID` | non | oui |
| `user_id` | `UUID` | oui | — |
| `action` | `VARCHAR(50)` | non | — |
| `occurred_at` | `TIMESTAMP WITH TIME ZONE` | non | — |
| `details` | `JSONB` | non | — |

Relations et contraintes :

- Cle etrangere `user_id` → `users.id` ; suppression `RESTRICT`.

Index declares :

- `ix_auth_events_audit_time` sur `occurred_at, id`.
- `ix_auth_events_user_id` sur `user_id`.

### auth_mail_outbox

Classe `AuthMail` — ligne 103 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `id` | `UUID` | non | oui |
| `payload_ciphertext` | `TEXT` | oui | — |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | non | — |
| `expires_at` | `TIMESTAMP WITH TIME ZONE` | non | — |
| `delivered_at` | `TIMESTAMP WITH TIME ZONE` | oui | — |
| `discarded_at` | `TIMESTAMP WITH TIME ZONE` | oui | — |
| `locked_until` | `TIMESTAMP WITH TIME ZONE` | oui | — |
| `attempts` | `INTEGER` | non | — |
| `last_error` | `VARCHAR(100)` | oui | — |

Relations et contraintes :

- Aucune contrainte supplementaire a la cle primaire dans les metadonnees de ce modele.

Index declares :

- `ix_auth_mail_outbox_pending` sur `delivered_at, discarded_at, locked_until`.

### auth_mfa

Classe `AuthMFA` — ligne 58 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `user_id` | `UUID` | non | oui |
| `secret_ciphertext` | `TEXT` | non | — |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | non | — |
| `confirmed_at` | `TIMESTAMP WITH TIME ZONE` | oui | — |
| `last_counter` | `BIGINT` | non | — |

Relations et contraintes :

- Cle etrangere `user_id` → `users.id` ; suppression `RESTRICT`.

### auth_sessions

Classe `AuthSession` — ligne 20 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `id` | `UUID` | non | oui |
| `user_id` | `UUID` | non | — |
| `family_id` | `UUID` | non | — |
| `access_hash` | `VARCHAR(64)` | non | — |
| `refresh_hash` | `VARCHAR(64)` | non | — |
| `access_expires_at` | `TIMESTAMP WITH TIME ZONE` | non | — |
| `refresh_expires_at` | `TIMESTAMP WITH TIME ZONE` | non | — |
| `mfa_verified` | `BOOLEAN` | non | — |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | non | — |
| `revoked_at` | `TIMESTAMP WITH TIME ZONE` | oui | — |
| `revoked_reason` | `VARCHAR(20)` | oui | — |

Relations et contraintes :

- Cle etrangere `user_id` → `users.id` ; suppression `RESTRICT`.
- UNIQUE : `access_hash`.
- UNIQUE : `refresh_hash`.

Index declares :

- `ix_auth_sessions_family_id` sur `family_id`.
- `ix_auth_sessions_user_id` sur `user_id`.

### auth_throttles

Classe `AuthThrottle` — ligne 81 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `key_hash` | `VARCHAR(64)` | non | oui |
| `window_started_at` | `TIMESTAMP WITH TIME ZONE` | non | — |
| `attempts` | `INTEGER` | non | — |

Relations et contraintes :

- CHECK : `attempts >= 0`.

### mfa_recovery_codes

Classe `MFARecoveryCode` — ligne 70 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `id` | `UUID` | non | oui |
| `user_id` | `UUID` | non | — |
| `token_hash` | `VARCHAR(64)` | non | — |
| `used_at` | `TIMESTAMP WITH TIME ZONE` | oui | — |

Relations et contraintes :

- Cle etrangere `user_id` → `users.id` ; suppression `RESTRICT`.
- UNIQUE : `token_hash`.

Index declares :

- `ix_mfa_recovery_codes_user_id` sur `user_id`.

## community — 4 tables

Modeles : [src/souplas/models/community.py](../../src/souplas/models/community.py).

### community_comment_events

Classe `CommentEvent` — ligne 110 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `id` | `UUID` | non | oui |
| `comment_id` | `UUID` | non | — |
| `version` | `INTEGER` | non | — |
| `actor_id` | `UUID` | non | — |
| `action` | `VARCHAR(40)` | non | — |
| `details` | `JSONB` | non | — |
| `occurred_at` | `TIMESTAMP WITH TIME ZONE` | non | — |

Relations et contraintes :

- CHECK : `action IN ('comment.created','comment.updated','comment.approved','comment.rejected','comment.hidden','comment.deleted')`.
- CHECK : `version > 0`.
- Cle etrangere `actor_id` → `users.id` ; suppression `RESTRICT`.
- Cle etrangere `comment_id` → `community_comments.id` ; suppression `RESTRICT`.
- UNIQUE : `comment_id, version`.

Index declares :

- `ix_community_comment_events_actor` sur `actor_id`.
- `ix_community_comment_events_audit_time` sur `occurred_at, id`.

### community_comments

Classe `Comment` — ligne 22 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `id` | `UUID` | non | oui |
| `publication_id` | `UUID` | non | — |
| `source_revision` | `INTEGER` | non | — |
| `language` | `VARCHAR(5)` | non | — |
| `parent_id` | `UUID` | oui | — |
| `parent_version` | `INTEGER` | oui | — |
| `author_id` | `UUID` | non | — |
| `author_display_name` | `VARCHAR(100)` | non | — |
| `body` | `TEXT` | non | — |
| `status` | `VARCHAR(20)` | non | — |
| `version` | `INTEGER` | non | — |
| `moderation_reason` | `TEXT` | oui | — |
| `moderated_by` | `UUID` | oui | — |
| `moderated_at` | `TIMESTAMP WITH TIME ZONE` | oui | — |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | non | — |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | non | — |

Relations et contraintes :

- CHECK : `length(trim(body)) BETWEEN 1 AND 5000`.
- CHECK : `moderated_by IS NULL OR moderated_by <> author_id`.
- CHECK : `language IN ('fr', 'ht', 'en')`.
- CHECK : `(moderated_by IS NULL) = (moderated_at IS NULL) AND (status NOT IN ('approved','rejected','hidden') OR moderated_by IS NOT NULL)`.
- CHECK : `(parent_id IS NULL) = (parent_version IS NULL) AND (parent_id IS NULL OR (parent_id <> id AND parent_version > 0))`.
- CHECK : `status <> 'pending' OR (moderated_by IS NULL AND moderation_reason IS NULL)`.
- CHECK : `status IN ('pending', 'approved', 'rejected', 'hidden', 'deleted')`.
- CHECK : `version > 0 AND source_revision > 0`.
- Cle etrangere `author_id` → `users.id` ; suppression `RESTRICT`.
- Cle etrangere `moderated_by` → `users.id` ; suppression `RESTRICT`.
- Cle etrangere `parent_id, parent_version` → `community_comment_events.comment_id, community_comment_events.version` ; suppression `RESTRICT`.
- Cle etrangere `publication_id, language, parent_id` → `community_comments.publication_id, community_comments.language, community_comments.id` ; suppression `RESTRICT`.
- Cle etrangere `publication_id` → `editorial_publications.id` ; suppression `RESTRICT`.
- Cle etrangere `publication_id, source_revision` → `editorial_revisions.publication_id, editorial_revisions.version` ; suppression `RESTRICT`.
- UNIQUE : `publication_id, language, id`.

Index declares :

- `ix_community_comments_author` sur `author_id, created_at, id`.
- `ix_community_comments_moderator` sur `moderated_by`.
- `ix_community_comments_parent` sur `parent_id, parent_version`.
- `ix_community_comments_public` sur `publication_id, language, parent_id, created_at, id` ; condition `status = 'approved'`.
- `ix_community_comments_publication_revision` sur `publication_id, source_revision`.
- `ix_community_comments_queue` sur `status, created_at, id`.

### community_report_events

Classe `ReportEvent` — ligne 188 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `id` | `UUID` | non | oui |
| `report_id` | `UUID` | non | — |
| `version` | `INTEGER` | non | — |
| `actor_id` | `UUID` | non | — |
| `action` | `VARCHAR(40)` | non | — |
| `details` | `JSONB` | non | — |
| `occurred_at` | `TIMESTAMP WITH TIME ZONE` | non | — |

Relations et contraintes :

- CHECK : `action IN ('report.created','report.resolved','report.dismissed')`.
- CHECK : `version > 0`.
- Cle etrangere `actor_id` → `users.id` ; suppression `RESTRICT`.
- Cle etrangere `report_id` → `community_reports.id` ; suppression `RESTRICT`.
- UNIQUE : `report_id, version`.

Index declares :

- `ix_community_report_events_actor` sur `actor_id`.
- `ix_community_report_events_audit_time` sur `occurred_at, id`.

### community_reports

Classe `CommentReport` — ligne 137 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `id` | `UUID` | non | oui |
| `comment_id` | `UUID` | non | — |
| `comment_version` | `INTEGER` | non | — |
| `reported_by` | `UUID` | non | — |
| `category` | `VARCHAR(20)` | non | — |
| `reason` | `TEXT` | non | — |
| `status` | `VARCHAR(20)` | non | — |
| `version` | `INTEGER` | non | — |
| `resolved_by` | `UUID` | oui | — |
| `resolved_at` | `TIMESTAMP WITH TIME ZONE` | oui | — |
| `resolution_reason` | `TEXT` | oui | — |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | non | — |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | non | — |

Relations et contraintes :

- CHECK : `category IN ('spam','abuse','hate','off_topic','other')`.
- CHECK : `resolved_by IS NULL OR resolved_by <> reported_by`.
- CHECK : `length(trim(reason)) BETWEEN 1 AND 2000`.
- CHECK : `(status = 'open') = (resolved_by IS NULL) AND (resolved_by IS NULL) = (resolved_at IS NULL) AND (resolved_by IS NULL) = (resolution_reason IS NULL)`.
- CHECK : `status IN ('open','resolved','dismissed')`.
- CHECK : `version > 0 AND comment_version > 0`.
- Cle etrangere `comment_id, comment_version` → `community_comment_events.comment_id, community_comment_events.version` ; suppression `RESTRICT`.
- Cle etrangere `comment_id` → `community_comments.id` ; suppression `RESTRICT`.
- Cle etrangere `reported_by` → `users.id` ; suppression `RESTRICT`.
- Cle etrangere `resolved_by` → `users.id` ; suppression `RESTRICT`.
- UNIQUE : `comment_id, comment_version, reported_by`.

Index declares :

- `ix_community_reports_queue` sur `status, created_at, id`.
- `ix_community_reports_reporter` sur `reported_by, created_at, id`.
- `ix_community_reports_resolver` sur `resolved_by`.

## editorial — 5 tables

Modeles : [src/souplas/models/editorial.py](../../src/souplas/models/editorial.py).

### editorial_events

Classe `PublicationEvent` — ligne 137 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `id` | `UUID` | non | oui |
| `publication_id` | `UUID` | non | — |
| `version` | `INTEGER` | non | — |
| `actor_id` | `UUID` | non | — |
| `action` | `VARCHAR(50)` | non | — |
| `details` | `JSONB` | non | — |
| `occurred_at` | `TIMESTAMP WITH TIME ZONE` | non | — |

Relations et contraintes :

- CHECK : `action IN ('publication.created', 'translation.added', 'translation.updated', 'publication.restored', 'publication.submitted', 'publication.approved', 'publication.changes_requested', 'publication.published', 'publication.reopened', 'publication.withdrawn', 'media.attached', 'media.updated', 'media.detached')`.
- Cle etrangere `actor_id` → `users.id` ; suppression `RESTRICT`.
- Cle etrangere `publication_id` → `editorial_publications.id` ; suppression `RESTRICT`.
- Cle etrangere `publication_id, version` → `editorial_revisions.publication_id, editorial_revisions.version` ; suppression `RESTRICT`.
- UNIQUE : `publication_id, version`.

Index declares :

- `ix_editorial_events_actor_id` sur `actor_id`.
- `ix_editorial_events_audit_time` sur `occurred_at, id`.

### editorial_live_translations

Classe `LiveTranslation` — ligne 171 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `id` | `UUID` | non | oui |
| `publication_id` | `UUID` | non | — |
| `version` | `INTEGER` | non | — |
| `language` | `VARCHAR(5)` | non | — |
| `slug` | `VARCHAR(160)` | non | — |
| `title` | `VARCHAR(200)` | non | — |
| `excerpt` | `TEXT` | non | — |
| `body` | `TEXT` | non | — |

Relations et contraintes :

- CHECK : `language IN ('fr', 'ht', 'en')`.
- CHECK : `version > 0`.
- Cle etrangere `publication_id` → `editorial_publications.id` ; suppression `RESTRICT`.
- Cle etrangere `publication_id, version` → `editorial_revisions.publication_id, editorial_revisions.version` ; suppression `RESTRICT`.
- UNIQUE : `publication_id, language`.
- UNIQUE : `language, slug`.

### editorial_publications

Classe `Publication` — ligne 22 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `id` | `UUID` | non | oui |
| `source_report_id` | `UUID` | non | — |
| `source_report_version` | `INTEGER` | non | — |
| `created_by` | `UUID` | non | — |
| `original_language` | `VARCHAR(5)` | non | — |
| `status` | `VARCHAR(20)` | non | — |
| `version` | `INTEGER` | non | — |
| `submitted_by` | `UUID` | oui | — |
| `approved_by` | `UUID` | oui | — |
| `published_version` | `INTEGER` | oui | — |
| `published_at` | `TIMESTAMP WITH TIME ZONE` | oui | — |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | non | — |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | non | — |

Relations et contraintes :

- CHECK : `(status IN ('approved', 'published')) = (approved_by IS NOT NULL)`.
- CHECK : `approved_by IS NULL OR (approved_by <> created_by AND approved_by <> submitted_by)`.
- CHECK : `original_language IN ('fr', 'ht', 'en')`.
- CHECK : `(published_version IS NULL) = (published_at IS NULL)`.
- CHECK : `published_version IS NULL OR (published_version > 0 AND published_version < version)`.
- CHECK : `status IN ('draft', 'submitted', 'changes_requested', 'approved', 'published', 'withdrawn')`.
- CHECK : `status NOT IN ('submitted', 'approved', 'published') OR submitted_by IS NOT NULL`.
- CHECK : `version > 0`.
- Cle etrangere `approved_by` → `users.id` ; suppression `RESTRICT`.
- Cle etrangere `created_by` → `users.id` ; suppression `RESTRICT`.
- Cle etrangere `id, published_version` → `editorial_revisions.publication_id, editorial_revisions.version` ; suppression `RESTRICT`.
- Cle etrangere `source_report_id` → `reporting_reports.id` ; suppression `RESTRICT`.
- Cle etrangere `source_report_id, source_report_version` → `reporting_revisions.report_id, reporting_revisions.version` ; suppression `RESTRICT`.
- Cle etrangere `submitted_by` → `users.id` ; suppression `RESTRICT`.
- UNIQUE : `source_report_id`.

Index declares :

- `ix_editorial_publications_approved_by` sur `approved_by`.
- `ix_editorial_publications_created` sur `created_at, id`.
- `ix_editorial_publications_created_by` sur `created_by`.
- `ix_editorial_publications_submitted_by` sur `submitted_by`.

### editorial_revisions

Classe `PublicationRevision` — ligne 116 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `id` | `UUID` | non | oui |
| `publication_id` | `UUID` | non | — |
| `version` | `INTEGER` | non | — |
| `actor_id` | `UUID` | non | — |
| `snapshot` | `JSONB` | non | — |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | non | — |

Relations et contraintes :

- CHECK : `version > 0`.
- Cle etrangere `actor_id` → `users.id` ; suppression `RESTRICT`.
- Cle etrangere `publication_id` → `editorial_publications.id` ; suppression `RESTRICT`.
- UNIQUE : `publication_id, version`.

Index declares :

- `ix_editorial_revisions_actor_id` sur `actor_id`.

### editorial_translations

Classe `PublicationTranslation` — ligne 90 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `id` | `UUID` | non | oui |
| `publication_id` | `UUID` | non | — |
| `language` | `VARCHAR(5)` | non | — |
| `slug` | `VARCHAR(160)` | non | — |
| `title` | `VARCHAR(200)` | non | — |
| `excerpt` | `TEXT` | non | — |
| `body` | `TEXT` | non | — |
| `created_by` | `UUID` | non | — |
| `updated_by` | `UUID` | non | — |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | non | — |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | non | — |

Relations et contraintes :

- CHECK : `language IN ('fr', 'ht', 'en')`.
- CHECK : `slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'`.
- Cle etrangere `created_by` → `users.id` ; suppression `RESTRICT`.
- Cle etrangere `publication_id` → `editorial_publications.id` ; suppression `RESTRICT`.
- Cle etrangere `updated_by` → `users.id` ; suppression `RESTRICT`.
- UNIQUE : `publication_id, language`.
- UNIQUE : `language, slug`.

Index declares :

- `ix_editorial_translations_created_by` sur `created_by`.
- `ix_editorial_translations_updated_by` sur `updated_by`.

## identity — 6 tables

Modeles : [src/souplas/models/identity.py](../../src/souplas/models/identity.py).

### permissions

Classe `Permission` — ligne 104 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `id` | `UUID` | non | oui |
| `code` | `VARCHAR(100)` | non | — |
| `description` | `TEXT` | oui | — |

Relations et contraintes :

- UNIQUE : `code`.

### role_permissions

Classe `RolePermission` — ligne 155 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `role_id` | `UUID` | non | oui |
| `permission_id` | `UUID` | non | oui |

Relations et contraintes :

- Cle etrangere `permission_id` → `permissions.id` ; suppression `CASCADE`.
- Cle etrangere `role_id` → `roles.id` ; suppression `CASCADE`.

Index declares :

- `ix_role_permissions_permission_id` sur `permission_id`.

### roles

Classe `Role` — ligne 85 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `id` | `UUID` | non | oui |
| `code` | `VARCHAR(50)` | non | — |
| `name` | `VARCHAR(100)` | non | — |
| `description` | `TEXT` | oui | — |
| `priority` | `SMALLINT` | non | — |
| `is_system` | `BOOLEAN` | non | — |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | non | — |

Relations et contraintes :

- UNIQUE : `code`.

### user_profiles

Classe `UserProfile` — ligne 69 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `user_id` | `UUID` | non | oui |
| `display_name` | `VARCHAR(100)` | non | — |
| `public_slug` | `VARCHAR(120)` | oui | — |
| `bio` | `TEXT` | oui | — |
| `preferred_language` | `VARCHAR(5)` | non | — |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | non | — |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | non | — |

Relations et contraintes :

- Cle etrangere `user_id` → `users.id` ; suppression `RESTRICT`.
- UNIQUE : `public_slug`.

### user_roles

Classe `UserRole` — ligne 117 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `id` | `UUID` | non | oui |
| `user_id` | `UUID` | non | — |
| `role_id` | `UUID` | non | — |
| `assigned_by` | `UUID` | oui | — |
| `assigned_at` | `TIMESTAMP WITH TIME ZONE` | non | — |
| `revoked_by` | `UUID` | oui | — |
| `revoked_at` | `TIMESTAMP WITH TIME ZONE` | oui | — |

Relations et contraintes :

- Cle etrangere `assigned_by` → `users.id` ; suppression `SET NULL`.
- Cle etrangere `revoked_by` → `users.id` ; suppression `SET NULL`.
- Cle etrangere `role_id` → `roles.id` ; suppression `RESTRICT`.
- Cle etrangere `user_id` → `users.id` ; suppression `RESTRICT`.

Index declares :

- `ix_user_roles_audit_assigned` sur `assigned_at, id`.
- `ix_user_roles_audit_revoked` sur `revoked_at, id`.
- `ix_user_roles_role_id` sur `role_id`.
- `uq_user_roles_active` sur `user_id, role_id` ; UNIQUE ; condition `revoked_at IS NULL`.

### users

Classe `User` — ligne 31 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `id` | `UUID` | non | oui |
| `email` | `CITEXT` | non | — |
| `password_hash` | `TEXT` | oui | — |
| `auth_provider` | `VARCHAR(30)` | non | — |
| `auth_subject` | `VARCHAR(255)` | oui | — |
| `status` | `VARCHAR(20)` | non | — |
| `email_verified_at` | `TIMESTAMP WITH TIME ZONE` | oui | — |
| `last_login_at` | `TIMESTAMP WITH TIME ZONE` | oui | — |
| `deleted_at` | `TIMESTAMP WITH TIME ZONE` | oui | — |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | non | — |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | non | — |

Relations et contraintes :

- UNIQUE : `auth_provider, auth_subject`.
- UNIQUE : `email`.

## media — 4 tables

Modeles : [src/souplas/models/media.py](../../src/souplas/models/media.py).

### editorial_live_media

Classe `LiveMedia` — ligne 121 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `id` | `UUID` | non | oui |
| `publication_id` | `UUID` | non | — |
| `version` | `INTEGER` | non | — |
| `media_id` | `UUID` | non | — |
| `language` | `VARCHAR(5)` | non | — |
| `position` | `INTEGER` | non | — |
| `is_cover` | `BOOLEAN` | non | — |
| `alt_text` | `VARCHAR(1000)` | non | — |
| `caption` | `TEXT` | oui | — |

Relations et contraintes :

- CHECK : `length(trim(alt_text)) > 0`.
- CHECK : `position >= 0 AND position < 20 AND version > 0`.
- Cle etrangere `media_id` → `media_assets.id` ; suppression `RESTRICT`.
- Cle etrangere `publication_id, language` → `editorial_live_translations.publication_id, editorial_live_translations.language` ; suppression `RESTRICT`.
- Cle etrangere `publication_id` → `editorial_publications.id` ; suppression `RESTRICT`.
- Cle etrangere `publication_id, version` → `editorial_revisions.publication_id, editorial_revisions.version` ; suppression `RESTRICT`.
- UNIQUE : `publication_id, language, media_id`.
- UNIQUE : `publication_id, language, position`.

Index declares :

- `ix_editorial_live_media_media_id` sur `media_id`.

### editorial_media

Classe `PublicationMedia` — ligne 84 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `id` | `UUID` | non | oui |
| `publication_id` | `UUID` | non | — |
| `media_id` | `UUID` | non | — |
| `language` | `VARCHAR(5)` | non | — |
| `position` | `INTEGER` | non | — |
| `is_cover` | `BOOLEAN` | non | — |
| `alt_text` | `VARCHAR(1000)` | non | — |
| `caption` | `TEXT` | oui | — |

Relations et contraintes :

- CHECK : `length(trim(alt_text)) > 0`.
- CHECK : `position >= 0 AND position < 20`.
- Cle etrangere `media_id` → `media_assets.id` ; suppression `RESTRICT`.
- Cle etrangere `publication_id` → `editorial_publications.id` ; suppression `RESTRICT`.
- Cle etrangere `publication_id, language` → `editorial_translations.publication_id, editorial_translations.language` ; suppression `RESTRICT`.
- UNIQUE : `publication_id, language, media_id`.
- UNIQUE : `publication_id, language, position`.

Index declares :

- `ix_editorial_media_media_id` sur `media_id`.
- `uq_editorial_media_cover` sur `publication_id, language` ; UNIQUE ; condition `is_cover`.

### media_assets

Classe `MediaAsset` — ligne 22 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `id` | `UUID` | non | oui |
| `uploaded_by` | `UUID` | non | — |
| `storage_key` | `VARCHAR(50)` | non | — |
| `content_type` | `VARCHAR(30)` | non | — |
| `sha256` | `VARCHAR(64)` | non | — |
| `size_bytes` | `INTEGER` | non | — |
| `width` | `INTEGER` | non | — |
| `height` | `INTEGER` | non | — |
| `title` | `VARCHAR(200)` | non | — |
| `credit` | `VARCHAR(300)` | non | — |
| `license` | `VARCHAR(200)` | non | — |
| `status` | `VARCHAR(20)` | non | — |
| `version` | `INTEGER` | non | — |
| `archived_by` | `UUID` | oui | — |
| `archived_at` | `TIMESTAMP WITH TIME ZONE` | oui | — |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | non | — |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | non | — |

Relations et contraintes :

- CHECK : `(status = 'archived') = (archived_at IS NOT NULL) AND (archived_at IS NULL) = (archived_by IS NULL)`.
- CHECK : `content_type IN ('image/jpeg', 'image/png', 'image/webp')`.
- CHECK : `width > 0 AND height > 0 AND size_bytes > 0 AND version > 0`.
- CHECK : `status IN ('active', 'archived')`.
- Cle etrangere `archived_by` → `users.id` ; suppression `RESTRICT`.
- Cle etrangere `uploaded_by` → `users.id` ; suppression `RESTRICT`.
- UNIQUE : `storage_key`.

Index declares :

- `ix_media_assets_archived_by` sur `archived_by`.
- `ix_media_assets_created` sur `created_at, id`.
- `ix_media_assets_uploaded_by` sur `uploaded_by`.

### media_events

Classe `MediaEvent` — ligne 63 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `id` | `UUID` | non | oui |
| `media_id` | `UUID` | non | — |
| `version` | `INTEGER` | non | — |
| `actor_id` | `UUID` | non | — |
| `action` | `VARCHAR(30)` | non | — |
| `details` | `JSONB` | non | — |
| `occurred_at` | `TIMESTAMP WITH TIME ZONE` | non | — |

Relations et contraintes :

- CHECK : `action IN ('media.uploaded', 'media.archived')`.
- CHECK : `version > 0`.
- Cle etrangere `actor_id` → `users.id` ; suppression `RESTRICT`.
- Cle etrangere `media_id` → `media_assets.id` ; suppression `RESTRICT`.
- UNIQUE : `media_id, version`.

Index declares :

- `ix_media_events_actor_id` sur `actor_id`.
- `ix_media_events_audit_time` sur `occurred_at, id`.

## newsletter — 7 tables

Modeles : [src/souplas/models/newsletter.py](../../src/souplas/models/newsletter.py).

### newsletter_articles

Classe `NewsletterArticle` — ligne 116 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `id` | `UUID` | non | oui |
| `campaign_id` | `UUID` | non | — |
| `publication_id` | `UUID` | non | — |
| `source_revision` | `INTEGER` | non | — |
| `position` | `INTEGER` | non | — |
| `slug` | `VARCHAR(160)` | non | — |
| `title` | `VARCHAR(200)` | non | — |
| `excerpt` | `TEXT` | non | — |

Relations et contraintes :

- CHECK : `position >= 0 AND position < 20 AND source_revision > 0`.
- Cle etrangere `campaign_id` → `newsletter_campaigns.id` ; suppression `RESTRICT`.
- Cle etrangere `publication_id, source_revision` → `editorial_revisions.publication_id, editorial_revisions.version` ; suppression `RESTRICT`.
- UNIQUE : `campaign_id, position`.
- UNIQUE : `campaign_id, publication_id`.

Index declares :

- `ix_newsletter_articles_source` sur `publication_id, source_revision`.

### newsletter_campaign_events

Classe `NewsletterCampaignEvent` — ligne 143 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `id` | `UUID` | non | oui |
| `campaign_id` | `UUID` | non | — |
| `actor_id` | `UUID` | non | — |
| `version` | `INTEGER` | non | — |
| `action` | `VARCHAR(40)` | non | — |
| `details` | `JSONB` | non | — |
| `occurred_at` | `TIMESTAMP WITH TIME ZONE` | non | — |

Relations et contraintes :

- CHECK : `action IN ('campaign.created','campaign.updated','campaign.queued','campaign.cancelled')`.
- CHECK : `version > 0`.
- Cle etrangere `actor_id` → `users.id` ; suppression `RESTRICT`.
- Cle etrangere `campaign_id` → `newsletter_campaigns.id` ; suppression `RESTRICT`.
- UNIQUE : `campaign_id, version`.

Index declares :

- `ix_newsletter_campaign_events_actor` sur `actor_id`.
- `ix_newsletter_campaign_events_audit_time` sur `occurred_at, id`.

### newsletter_campaigns

Classe `NewsletterCampaign` — ligne 90 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `id` | `UUID` | non | oui |
| `created_by` | `UUID` | non | — |
| `language` | `VARCHAR(5)` | non | — |
| `subject` | `VARCHAR(200)` | non | — |
| `introduction` | `TEXT` | non | — |
| `status` | `VARCHAR(20)` | non | — |
| `version` | `INTEGER` | non | — |
| `queued_by` | `UUID` | oui | — |
| `queued_at` | `TIMESTAMP WITH TIME ZONE` | oui | — |
| `recipient_count` | `INTEGER` | non | — |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | non | — |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | non | — |

Relations et contraintes :

- CHECK : `queued_by IS NULL OR queued_by <> created_by`.
- CHECK : `language IN ('fr','ht','en')`.
- CHECK : `status <> 'queued' OR queued_by IS NOT NULL`.
- CHECK : `(queued_by IS NULL) = (queued_at IS NULL)`.
- CHECK : `status IN ('draft','queued','cancelled')`.
- CHECK : `version > 0 AND recipient_count >= 0`.
- Cle etrangere `created_by` → `users.id` ; suppression `RESTRICT`.
- Cle etrangere `queued_by` → `users.id` ; suppression `RESTRICT`.

Index declares :

- `ix_newsletter_campaigns_created` sur `created_at, id`.
- `ix_newsletter_campaigns_creator` sur `created_by`.
- `ix_newsletter_campaigns_queue_actor` sur `queued_by`.

### newsletter_confirmations

Classe `NewsletterConfirmation` — ligne 52 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `id` | `UUID` | non | oui |
| `subscriber_id` | `UUID` | non | — |
| `token_hash` | `VARCHAR(64)` | non | — |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | non | — |
| `expires_at` | `TIMESTAMP WITH TIME ZONE` | non | — |
| `used_at` | `TIMESTAMP WITH TIME ZONE` | oui | — |

Relations et contraintes :

- Cle etrangere `subscriber_id` → `newsletter_subscribers.id` ; suppression `RESTRICT`.
- UNIQUE : `token_hash`.

Index declares :

- `ix_newsletter_confirmations_subscriber` sur `subscriber_id`.

### newsletter_deliveries

Classe `NewsletterDelivery` — ligne 168 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `id` | `UUID` | non | oui |
| `subscriber_id` | `UUID` | non | — |
| `campaign_id` | `UUID` | oui | — |
| `confirmation_id` | `UUID` | oui | — |
| `generation` | `INTEGER` | non | — |
| `kind` | `VARCHAR(20)` | non | — |
| `payload_ciphertext` | `TEXT` | oui | — |
| `status` | `VARCHAR(20)` | non | — |
| `attempts` | `INTEGER` | non | — |
| `next_attempt_at` | `TIMESTAMP WITH TIME ZONE` | non | — |
| `expires_at` | `TIMESTAMP WITH TIME ZONE` | non | — |
| `lease_id` | `UUID` | oui | — |
| `locked_until` | `TIMESTAMP WITH TIME ZONE` | oui | — |
| `delivered_at` | `TIMESTAMP WITH TIME ZONE` | oui | — |
| `last_error` | `VARCHAR(100)` | oui | — |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | non | — |

Relations et contraintes :

- CHECK : `attempts >= 0 AND generation >= 0`.
- CHECK : `(status = 'sent') = (delivered_at IS NOT NULL)`.
- CHECK : `kind IN ('confirmation','welcome','campaign')`.
- CHECK : `(lease_id IS NULL) = (locked_until IS NULL)`.
- CHECK : `(status = 'pending') = (payload_ciphertext IS NOT NULL)`.
- CHECK : `(kind = 'campaign') = (campaign_id IS NOT NULL) AND (kind = 'confirmation') = (confirmation_id IS NOT NULL)`.
- CHECK : `status IN ('pending','sent','discarded','failed')`.
- Cle etrangere `campaign_id` → `newsletter_campaigns.id` ; suppression `RESTRICT`.
- Cle etrangere `confirmation_id` → `newsletter_confirmations.id` ; suppression `RESTRICT`.
- Cle etrangere `subscriber_id` → `newsletter_subscribers.id` ; suppression `RESTRICT`.
- UNIQUE : `campaign_id, subscriber_id, generation`.

Index declares :

- `ix_newsletter_deliveries_confirmation` sur `confirmation_id`.
- `ix_newsletter_deliveries_ready` sur `status, next_attempt_at, locked_until, created_at`.
- `ix_newsletter_deliveries_subscriber` sur `subscriber_id, status`.

### newsletter_subscriber_events

Classe `NewsletterSubscriberEvent` — ligne 65 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `id` | `UUID` | non | oui |
| `subscriber_id` | `UUID` | non | — |
| `version` | `INTEGER` | non | — |
| `action` | `VARCHAR(40)` | non | — |
| `details` | `JSONB` | non | — |
| `occurred_at` | `TIMESTAMP WITH TIME ZONE` | non | — |

Relations et contraintes :

- CHECK : `action IN ('subscription.requested','subscription.confirmed','subscription.unsubscribed')`.
- CHECK : `version > 0`.
- Cle etrangere `subscriber_id` → `newsletter_subscribers.id` ; suppression `RESTRICT`.
- UNIQUE : `subscriber_id, version`.

Index declares :

- `ix_newsletter_subscriber_events_audit_time` sur `occurred_at, id`.

### newsletter_subscribers

Classe `NewsletterSubscriber` — ligne 22 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `id` | `UUID` | non | oui |
| `email` | `CITEXT` | non | — |
| `language` | `VARCHAR(5)` | non | — |
| `status` | `VARCHAR(20)` | non | — |
| `version` | `INTEGER` | non | — |
| `generation` | `INTEGER` | non | — |
| `requested_at` | `TIMESTAMP WITH TIME ZONE` | non | — |
| `confirmed_at` | `TIMESTAMP WITH TIME ZONE` | oui | — |
| `unsubscribed_at` | `TIMESTAMP WITH TIME ZONE` | oui | — |
| `unsubscribe_hash` | `VARCHAR(64)` | oui | — |
| `unsubscribe_ciphertext` | `TEXT` | oui | — |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | non | — |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | non | — |

Relations et contraintes :

- CHECK : `status <> 'active' OR (confirmed_at IS NOT NULL AND unsubscribe_hash IS NOT NULL AND unsubscribe_ciphertext IS NOT NULL)`.
- CHECK : `language IN ('fr','ht','en')`.
- CHECK : `status IN ('pending','active','unsubscribed')`.
- CHECK : `status <> 'unsubscribed' OR unsubscribed_at IS NOT NULL`.
- CHECK : `version > 0 AND generation >= 0`.
- UNIQUE : `email`.
- UNIQUE : `unsubscribe_hash`.

Index declares :

- `ix_newsletter_subscribers_audience` sur `status, language, id`.

## reporting — 6 tables

Modeles : [src/souplas/models/reporting.py](../../src/souplas/models/reporting.py).

### reporting_assignments

Classe `ReportingAssignment` — ligne 47 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `id` | `UUID` | non | oui |
| `proposal_id` | `UUID` | non | — |
| `reporter_id` | `UUID` | non | — |
| `assigned_by` | `UUID` | non | — |
| `assigned_at` | `TIMESTAMP WITH TIME ZONE` | non | — |
| `due_at` | `TIMESTAMP WITH TIME ZONE` | oui | — |
| `revoked_at` | `TIMESTAMP WITH TIME ZONE` | oui | — |
| `revoked_by` | `UUID` | oui | — |

Relations et contraintes :

- CHECK : `(revoked_at IS NULL) = (revoked_by IS NULL)`.
- Cle etrangere `assigned_by` → `users.id` ; suppression `RESTRICT`.
- Cle etrangere `proposal_id` → `reporting_proposals.id` ; suppression `RESTRICT`.
- Cle etrangere `reporter_id` → `users.id` ; suppression `RESTRICT`.
- Cle etrangere `revoked_by` → `users.id` ; suppression `RESTRICT`.

Index declares :

- `ix_reporting_assignments_assigned_by` sur `assigned_by`.
- `ix_reporting_assignments_reporter_id` sur `reporter_id`.
- `ix_reporting_assignments_revoked_by` sur `revoked_by`.
- `uq_reporting_assignments_active` sur `proposal_id` ; UNIQUE ; condition `revoked_at IS NULL`.

### reporting_events

Classe `ReportingEvent` — ligne 144 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `id` | `UUID` | non | oui |
| `proposal_id` | `UUID` | non | — |
| `actor_id` | `UUID` | non | — |
| `action` | `VARCHAR(50)` | non | — |
| `details` | `JSONB` | non | — |
| `occurred_at` | `TIMESTAMP WITH TIME ZONE` | non | — |

Relations et contraintes :

- Cle etrangere `actor_id` → `users.id` ; suppression `RESTRICT`.
- Cle etrangere `proposal_id` → `reporting_proposals.id` ; suppression `RESTRICT`.

Index declares :

- `ix_reporting_events_actor_id` sur `actor_id`.
- `ix_reporting_events_audit_time` sur `occurred_at, id`.
- `ix_reporting_events_proposal_time` sur `proposal_id, occurred_at, id`.

### reporting_proposals

Classe `Proposal` — ligne 27 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `id` | `UUID` | non | oui |
| `author_id` | `UUID` | non | — |
| `title` | `VARCHAR(200)` | non | — |
| `summary` | `TEXT` | non | — |
| `location` | `VARCHAR(200)` | oui | — |
| `status` | `VARCHAR(20)` | non | — |
| `version` | `INTEGER` | non | — |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | non | — |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | non | — |

Relations et contraintes :

- CHECK : `status IN ('draft', 'submitted', 'accepted', 'rejected')`.
- CHECK : `version > 0`.
- Cle etrangere `author_id` → `users.id` ; suppression `RESTRICT`.

Index declares :

- `ix_reporting_proposals_author_created` sur `author_id, created_at, id`.
- `ix_reporting_proposals_status_created` sur `status, created_at, id`.

### reporting_reports

Classe `Report` — ligne 79 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `id` | `UUID` | non | oui |
| `proposal_id` | `UUID` | non | — |
| `created_by` | `UUID` | non | — |
| `title` | `VARCHAR(200)` | non | — |
| `body` | `TEXT` | non | — |
| `language` | `VARCHAR(5)` | non | — |
| `status` | `VARCHAR(20)` | non | — |
| `version` | `INTEGER` | non | — |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | non | — |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | non | — |

Relations et contraintes :

- CHECK : `language IN ('fr', 'ht', 'en')`.
- CHECK : `status IN ('draft', 'submitted', 'changes_requested', 'accepted')`.
- CHECK : `version > 0`.
- Cle etrangere `created_by` → `users.id` ; suppression `RESTRICT`.
- Cle etrangere `proposal_id` → `reporting_proposals.id` ; suppression `RESTRICT`.
- UNIQUE : `proposal_id`.

Index declares :

- `ix_reporting_reports_created_by` sur `created_by`.
- `ix_reporting_reports_status_created` sur `status, created_at, id`.

### reporting_revisions

Classe `ReportRevision` — ligne 123 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `id` | `UUID` | non | oui |
| `report_id` | `UUID` | non | — |
| `version` | `INTEGER` | non | — |
| `actor_id` | `UUID` | non | — |
| `snapshot` | `JSONB` | non | — |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | non | — |

Relations et contraintes :

- CHECK : `version > 0`.
- Cle etrangere `actor_id` → `users.id` ; suppression `RESTRICT`.
- Cle etrangere `report_id` → `reporting_reports.id` ; suppression `RESTRICT`.

Index declares :

- `ix_reporting_revisions_actor_id` sur `actor_id`.
- `uq_reporting_revisions_version` sur `report_id, version` ; UNIQUE.

### reporting_sources

Classe `ReportSource` — ligne 105 du modele.

| Colonne | Type SQL declare | NULL autorise | PK |
|---|---|---|---|
| `id` | `UUID` | non | oui |
| `report_id` | `UUID` | non | — |
| `position` | `INTEGER` | non | — |
| `label` | `VARCHAR(200)` | non | — |
| `url` | `TEXT` | oui | — |
| `notes` | `TEXT` | oui | — |

Relations et contraintes :

- CHECK : `position >= 0`.
- Cle etrangere `report_id` → `reporting_reports.id` ; suppression `RESTRICT`.

Index declares :

- `uq_reporting_sources_position` sur `report_id, position` ; UNIQUE.
