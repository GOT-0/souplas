# Index des fichiers, classes et fonctions

Cet index provient de la lecture syntaxique des fichiers du projet, au niveau de `0010_operations`. Il ne lit pas `.env` ni les donnees de PostgreSQL. Les numeros de ligne servent avec `Ctrl+G` dans VS Code. Les liens ouvrent les vrais fichiers. Les portees de classe peuvent contenir les methodes listees juste apres.

Une entree est un point de navigation ; son comportement se comprend en lisant son corps, ses appels et ses tests. Les fichiers vides `__init__.py` definissent des paquets. Les entrees HTTP ci-dessous utilisent le prefixe par defaut `/api/v1` du projet.

Documents de configuration a lire : [AGENTS.md](../../AGENTS.md), [README.md](../../README.md), [compose.yaml](../../compose.yaml), [Dockerfile](../../Dockerfile), [pyproject.toml](../../pyproject.toml), [uv.lock](../../uv.lock), [alembic.ini](../../alembic.ini) et [.env.example](../../.env.example). La configuration locale privee `.env` se consulte sans partager ses valeurs.

## Application : points d entree

### src/souplas/main.py

[Ouvrir le fichier](../../src/souplas/main.py) — 69 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `lifespan` | fonction async | 15–17 | — |
| `create_app` | fonction | 20–66 | — |
| `create_app.<local>.auth_no_cache` | fonction locale async | 44–64 | — |

### src/souplas/cli.py

[Ouvrir le fichier](../../src/souplas/cli.py) — 86 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `bootstrap` | fonction async | 18–28 | — |
| `deliver` | fonction async | 31–43 | — |
| `purge_analytics` | fonction async | 46–52 | — |
| `main` | fonction | 55–82 | — |

### src/souplas/__init__.py

[Ouvrir le fichier](../../src/souplas/__init__.py) — 1 lignes.

Ce fichier contient des imports, des declarations de module, un assemblage, ou est vide ; il ne definit pas de classe ni de fonction.

## Configuration

### src/souplas/core/__init__.py

[Ouvrir le fichier](../../src/souplas/core/__init__.py) — 1 lignes.

Ce fichier contient des imports, des declarations de module, un assemblage, ou est vide ; il ne definit pas de classe ni de fonction.

### src/souplas/core/config.py

[Ouvrir le fichier](../../src/souplas/core/config.py) — 73 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `Settings` | classe | 9–68 | — |
| `Settings.newsletter_origin` | methode | 45–56 | — |
| `Settings.empty_optional_setting` | methode | 67–68 | — |
| `get_settings` | fonction | 72–73 | — |

## Connexion et base ORM

### src/souplas/db/__init__.py

[Ouvrir le fichier](../../src/souplas/db/__init__.py) — 1 lignes.

Ce fichier contient des imports, des declarations de module, un assemblage, ou est vide ; il ne definit pas de classe ni de fonction.

### src/souplas/db/base.py

[Ouvrir le fichier](../../src/souplas/db/base.py) — 30 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `Base` | classe | 15–16 | — |
| `TimestampMixin` | classe | 19–30 | — |

### src/souplas/db/session.py

[Ouvrir le fichier](../../src/souplas/db/session.py) — 29 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `get_db_session` | fonction async | 23–29 | — |

## Routes et dependances HTTP

### src/souplas/api/__init__.py

[Ouvrir le fichier](../../src/souplas/api/__init__.py) — 1 lignes.

Ce fichier contient des imports, des declarations de module, un assemblage, ou est vide ; il ne definit pas de classe ni de fonction.

### src/souplas/api/dependencies.py

[Ouvrir le fichier](../../src/souplas/api/dependencies.py) — 149 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `get_auth_service` | fonction | 27–28 | — |
| `get_reporting_service` | fonction | 34–35 | — |
| `get_editorial_service` | fonction | 41–42 | — |
| `get_public_publications_service` | fonction | 48–49 | — |
| `get_principal` | fonction async | 57–63 | — |
| `get_media_service` | fonction | 69–70 | — |
| `get_public_media_service` | fonction | 76–77 | — |
| `get_community_service` | fonction | 83–84 | — |
| `get_public_community_service` | fonction | 90–91 | — |
| `get_newsletter_service` | fonction | 97–98 | — |
| `get_subscription_service` | fonction | 104–105 | — |
| `rate_limit_request` | fonction async | 111–113 | — |
| `rate_limit_mfa` | fonction async | 116–117 | — |
| `get_advertising_service` | fonction | 120–121 | — |
| `get_public_advertising_service` | fonction | 127–130 | — |
| `get_analytics_service` | fonction | 138–139 | — |
| `get_audit_service` | fonction | 145–146 | — |

### src/souplas/api/errors.py

[Ouvrir le fichier](../../src/souplas/api/errors.py) — 77 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `install_error_handlers` | fonction | 21–77 | — |
| `install_error_handlers.<local>.operational_error` | fonction locale async | 24–25 | — |
| `install_error_handlers.<local>.newsletter_error` | fonction locale async | 28–29 | — |
| `install_error_handlers.<local>.community_error` | fonction locale async | 32–33 | — |
| `install_error_handlers.<local>.media_error` | fonction locale async | 36–37 | — |
| `install_error_handlers.<local>.editorial_error` | fonction locale async | 40–41 | — |
| `install_error_handlers.<local>.reporting_error` | fonction locale async | 44–45 | — |
| `install_error_handlers.<local>.auth_error` | fonction locale async | 48–56 | — |
| `install_error_handlers.<local>.permission_denied` | fonction locale async | 59–60 | — |
| `install_error_handlers.<local>.identity_missing` | fonction locale async | 64–67 | — |
| `install_error_handlers.<local>.duplicate_role` | fonction locale async | 70–71 | — |
| `install_error_handlers.<local>.validation_error` | fonction locale async | 74–77 | — |

### src/souplas/api/media_limits.py

[Ouvrir le fichier](../../src/souplas/api/media_limits.py) — 54 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `MediaUploadLimitMiddleware` | classe | 5–54 | — |
| `MediaUploadLimitMiddleware.__init__` | methode | 6–9 | — |
| `MediaUploadLimitMiddleware.__call__` | methode async | 11–47 | — |
| `MediaUploadLimitMiddleware.__call__.<local>.bounded_receive` | fonction locale async | 40–45 | — |
| `MediaUploadLimitMiddleware._reject` | methode async | 49–54 | — |

### src/souplas/api/newsletter_pages.py

[Ouvrir le fichier](../../src/souplas/api/newsletter_pages.py) — 51 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `action_page` | fonction | 8–51 | — |

### src/souplas/api/router.py

[Ouvrir le fichier](../../src/souplas/api/router.py) — 30 lignes.

Ce fichier contient des imports, des declarations de module, un assemblage, ou est vide ; il ne definit pas de classe ni de fonction.

### src/souplas/api/routes/__init__.py

[Ouvrir le fichier](../../src/souplas/api/routes/__init__.py) — 1 lignes.

Ce fichier contient des imports, des declarations de module, un assemblage, ou est vide ; il ne definit pas de classe ni de fonction.

### src/souplas/api/routes/advertising.py

[Ouvrir le fichier](../../src/souplas/api/routes/advertising.py) — 101 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `campaign_events` | fonction async | 23–30 | GET /api/v1/advertising/campaigns/{identifier}/events |
| `placements` | fonction async | 34–40 | GET /api/v1/advertising/placements/{placement} |
| `create` | fonction async | 44–47 | POST /api/v1/advertising/campaigns |
| `campaigns` | fonction async | 51–54 | GET /api/v1/advertising/campaigns |
| `campaign` | fonction async | 58–61 | GET /api/v1/advertising/campaigns/{identifier} |
| `update` | fonction async | 65–71 | PUT /api/v1/advertising/campaigns/{identifier} |
| `activate` | fonction async | 75–81 | POST /api/v1/advertising/campaigns/{identifier}/activate |
| `pause` | fonction async | 85–91 | POST /api/v1/advertising/campaigns/{identifier}/pause |
| `archive` | fonction async | 95–101 | POST /api/v1/advertising/campaigns/{identifier}/archive |

### src/souplas/api/routes/analytics.py

[Ouvrir le fichier](../../src/souplas/api/routes/analytics.py) — 114 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `receipt_limit` | fonction async | 28–31 | — |
| `event_limit` | fonction async | 34–37 | — |
| `article_receipt` | fonction async | 41–47 | POST /api/v1/analytics/publications/{identifier}/receipt |
| `advertisement_receipt` | fonction async | 53–59 | POST /api/v1/analytics/advertisements/{identifier}/receipt |
| `record` | fonction async | 63–66 | POST /api/v1/analytics/events |
| `overview` | fonction async | 70–71 | GET /api/v1/analytics/overview |
| `article_statistics` | fonction async | 75–85 | GET /api/v1/analytics/publications |
| `advertisement_statistics` | fonction async | 89–99 | GET /api/v1/analytics/advertisements |
| `audit_events` | fonction async | 103–114 | GET /api/v1/audit/events |

### src/souplas/api/routes/auth.py

[Ouvrir le fichier](../../src/souplas/api/routes/auth.py) — 110 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `register` | fonction async | 30–35 | POST /api/v1/auth/register |
| `verify_email` | fonction async | 39–41 | POST /api/v1/auth/verify-email |
| `resend_verification` | fonction async | 45–50 | POST /api/v1/auth/resend-verification |
| `forgot_password` | fonction async | 54–59 | POST /api/v1/auth/forgot-password |
| `reset_password` | fonction async | 63–65 | POST /api/v1/auth/reset-password |
| `login` | fonction async | 69–74 | POST /api/v1/auth/login |
| `refresh` | fonction async | 78–79 | POST /api/v1/auth/refresh |
| `logout` | fonction async | 83–85 | POST /api/v1/auth/logout |
| `me` | fonction async | 89–90 | GET /api/v1/auth/me |
| `setup_mfa` | fonction async | 94–99 | POST /api/v1/auth/mfa/setup |
| `confirm_mfa` | fonction async | 105–110 | POST /api/v1/auth/mfa/confirm |

### src/souplas/api/routes/community.py

[Ouvrir le fichier](../../src/souplas/api/routes/community.py) — 173 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `public_comments` | fonction async | 27–35 | GET /api/v1/community/publications/{publication_id}/comments |
| `create_comment` | fonction async | 41–47 | POST /api/v1/community/publications/{publication_id}/comments |
| `own_comments` | fonction async | 51–58 | GET /api/v1/community/comments/me |
| `own_comment` | fonction async | 62–65 | GET /api/v1/community/comments/me/{comment_id} |
| `public_comment` | fonction async | 69–70 | GET /api/v1/community/comments/{comment_id} |
| `edit_comment` | fonction async | 74–80 | PUT /api/v1/community/comments/{comment_id} |
| `delete_comment` | fonction async | 84–90 | DELETE /api/v1/community/comments/{comment_id} |
| `report_comment` | fonction async | 94–97 | POST /api/v1/community/comments/{comment_id}/reports |
| `own_reports` | fonction async | 101–108 | GET /api/v1/community/reports/me |
| `comment_queue` | fonction async | 112–123 | GET /api/v1/community/moderation/comments |
| `moderate_comment` | fonction async | 127–133 | POST /api/v1/community/moderation/comments/{comment_id} |
| `comment_events` | fonction async | 137–144 | GET /api/v1/community/moderation/comments/{comment_id}/events |
| `report_queue` | fonction async | 148–155 | GET /api/v1/community/moderation/reports |
| `resolve_report` | fonction async | 159–162 | POST /api/v1/community/moderation/reports/{report_id}/resolve |
| `report_events` | fonction async | 166–173 | GET /api/v1/community/moderation/reports/{report_id}/events |

### src/souplas/api/routes/editorial.py

[Ouvrir le fichier](../../src/souplas/api/routes/editorial.py) — 232 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `publications` | fonction async | 32–43 | GET /api/v1/editorial/publications |
| `create_publication` | fonction async | 47–52 | POST /api/v1/editorial/publications |
| `publication` | fonction async | 56–61 | GET /api/v1/editorial/publications/{publication_id} |
| `add_translation` | fonction async | 69–75 | POST /api/v1/editorial/publications/{publication_id}/translations |
| `translation` | fonction async | 81–87 | GET /api/v1/editorial/publications/{publication_id}/translations/{language} |
| `update_translation` | fonction async | 93–100 | PUT /api/v1/editorial/publications/{publication_id}/translations/{language} |
| `revisions` | fonction async | 104–111 | GET /api/v1/editorial/publications/{publication_id}/revisions |
| `revision` | fonction async | 115–121 | GET /api/v1/editorial/publications/{publication_id}/revisions/{version} |
| `events` | fonction async | 125–132 | GET /api/v1/editorial/publications/{publication_id}/events |
| `restore` | fonction async | 136–142 | POST /api/v1/editorial/publications/{publication_id}/restore |
| `submit` | fonction async | 146–152 | POST /api/v1/editorial/publications/{publication_id}/submit |
| `review` | fonction async | 156–162 | POST /api/v1/editorial/publications/{publication_id}/review |
| `publish` | fonction async | 166–172 | POST /api/v1/editorial/publications/{publication_id}/publish |
| `reopen` | fonction async | 176–182 | POST /api/v1/editorial/publications/{publication_id}/reopen |
| `withdraw` | fonction async | 186–192 | POST /api/v1/editorial/publications/{publication_id}/withdraw |
| `attach_media` | fonction async | 198–204 | POST /api/v1/editorial/publications/{publication_id}/media |
| `update_media` | fonction async | 210–218 | PUT /api/v1/editorial/publications/{publication_id}/media/{language}/{media_id} |
| `detach_media` | fonction async | 224–232 | DELETE /api/v1/editorial/publications/{publication_id}/media/{language}/{media_id} |

### src/souplas/api/routes/health.py

[Ouvrir le fichier](../../src/souplas/api/routes/health.py) — 29 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `liveness` | fonction async | 15–16 | GET /api/v1/health/live |
| `readiness` | fonction async | 20–29 | GET /api/v1/health/ready |

### src/souplas/api/routes/identity.py

[Ouvrir le fichier](../../src/souplas/api/routes/identity.py) — 44 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `roles` | fonction async | 17–18 | GET /api/v1/identity/roles |
| `permissions` | fonction async | 22–26 | GET /api/v1/identity/permissions |
| `assign_role` | fonction async | 30–35 | POST /api/v1/identity/users/{user_id}/roles |
| `revoke_role` | fonction async | 39–44 | POST /api/v1/identity/users/{user_id}/roles/revoke |

### src/souplas/api/routes/media.py

[Ouvrir le fichier](../../src/souplas/api/routes/media.py) — 80 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `upload` | fonction async | 15–28 | POST /api/v1/media |
| `list_media` | fonction async | 32–39 | GET /api/v1/media |
| `metadata` | fonction async | 43–46 | GET /api/v1/media/{media_id} |
| `image_response` | fonction | 49–59 | — |
| `preview` | fonction async | 63–67 | GET /api/v1/media/{media_id}/preview |
| `public_content` | fonction async | 71–73 | GET /api/v1/media/{media_id}/content |
| `archive` | fonction async | 77–80 | POST /api/v1/media/{media_id}/archive |

### src/souplas/api/routes/newsletter.py

[Ouvrir le fichier](../../src/souplas/api/routes/newsletter.py) — 149 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `public_limit` | fonction async | 25–27 | — |
| `subscribe` | fonction async | 34–38 | POST /api/v1/newsletter/subscribe |
| `confirm` | fonction async | 42–46 | POST /api/v1/newsletter/confirm |
| `unsubscribe` | fonction async | 50–54 | POST /api/v1/newsletter/unsubscribe |
| `confirm_page` | fonction async | 58–59 | GET /api/v1/newsletter/confirm |
| `unsubscribe_page` | fonction async | 63–64 | GET /api/v1/newsletter/unsubscribe |
| `create_campaign` | fonction async | 68–71 | POST /api/v1/newsletter/campaigns |
| `campaigns` | fonction async | 75–78 | GET /api/v1/newsletter/campaigns |
| `campaign` | fonction async | 82–85 | GET /api/v1/newsletter/campaigns/{campaign_id} |
| `update_campaign` | fonction async | 89–95 | PUT /api/v1/newsletter/campaigns/{campaign_id} |
| `queue_campaign` | fonction async | 99–105 | POST /api/v1/newsletter/campaigns/{campaign_id}/queue |
| `cancel_campaign` | fonction async | 109–115 | POST /api/v1/newsletter/campaigns/{campaign_id}/cancel |
| `campaign_events` | fonction async | 119–126 | GET /api/v1/newsletter/campaigns/{campaign_id}/events |
| `subscribers` | fonction async | 130–138 | GET /api/v1/newsletter/subscribers |
| `subscription_events` | fonction async | 142–149 | GET /api/v1/newsletter/subscribers/{subscriber_id}/events |

### src/souplas/api/routes/publications.py

[Ouvrir le fichier](../../src/souplas/api/routes/publications.py) — 24 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `publications` | fonction async | 11–17 | GET /api/v1/publications |
| `publication` | fonction async | 21–24 | GET /api/v1/publications/{language}/{slug} |

### src/souplas/api/routes/reporting.py

[Ouvrir le fichier](../../src/souplas/api/routes/reporting.py) — 199 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `reporters` | fonction async | 32–38 | GET /api/v1/reporting/reporters |
| `proposals` | fonction async | 42–49 | GET /api/v1/reporting/proposals |
| `create_proposal` | fonction async | 53–58 | POST /api/v1/reporting/proposals |
| `proposal` | fonction async | 62–67 | GET /api/v1/reporting/proposals/{proposal_id} |
| `update_proposal` | fonction async | 71–77 | PUT /api/v1/reporting/proposals/{proposal_id} |
| `submit_proposal` | fonction async | 81–87 | POST /api/v1/reporting/proposals/{proposal_id}/submit |
| `decide_proposal` | fonction async | 91–97 | POST /api/v1/reporting/proposals/{proposal_id}/decision |
| `assign_proposal` | fonction async | 103–109 | POST /api/v1/reporting/proposals/{proposal_id}/assignments |
| `assignments` | fonction async | 113–118 | GET /api/v1/reporting/proposals/{proposal_id}/assignments |
| `events` | fonction async | 122–129 | GET /api/v1/reporting/proposals/{proposal_id}/events |
| `reports` | fonction async | 133–140 | GET /api/v1/reporting/reports |
| `create_report` | fonction async | 144–149 | POST /api/v1/reporting/reports |
| `report` | fonction async | 153–158 | GET /api/v1/reporting/reports/{report_id} |
| `update_report` | fonction async | 162–168 | PUT /api/v1/reporting/reports/{report_id} |
| `submit_report` | fonction async | 172–178 | POST /api/v1/reporting/reports/{report_id}/submit |
| `review_report` | fonction async | 182–188 | POST /api/v1/reporting/reports/{report_id}/review |
| `revisions` | fonction async | 192–199 | GET /api/v1/reporting/reports/{report_id}/revisions |

## Contrats Pydantic

### src/souplas/schemas/__init__.py

[Ouvrir le fichier](../../src/souplas/schemas/__init__.py) — 1 lignes.

Ce fichier contient des imports, des declarations de module, un assemblage, ou est vide ; il ne definit pas de classe ni de fonction.

### src/souplas/schemas/advertising.py

[Ouvrir le fichier](../../src/souplas/schemas/advertising.py) — 122 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `AdvertisementContent` | classe | 24–57 | — |
| `AdvertisementContent.safe_destination` | methode | 40–49 | — |
| `AdvertisementContent.schedule_image` | methode | 52–57 | — |
| `AdvertisementUpdate` | classe | 60–61 | — |
| `AdvertisementAction` | classe | 64–65 | — |
| `AdvertisementResponse` | classe | 68–88 | — |
| `AdvertisementImage` | classe | 91–99 | — |
| `AdvertisementEventResponse` | classe | 102–109 | — |
| `PublicAdvertisement` | classe | 112–122 | — |

### src/souplas/schemas/analytics.py

[Ouvrir le fichier](../../src/souplas/schemas/analytics.py) — 76 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `ArticleReceiptInput` | classe | 13–14 | — |
| `AdvertisementReceiptInput` | classe | 17–18 | — |
| `ReceiptResponse` | classe | 21–23 | — |
| `RecordEventInput` | classe | 26–27 | — |
| `RecordEventResponse` | classe | 30–31 | — |
| `ArticleStatistics` | classe | 34–39 | — |
| `AdvertisementStatistics` | classe | 42–48 | — |
| `OverviewResponse` | classe | 51–60 | — |
| `AuditResponse` | classe | 68–76 | — |

### src/souplas/schemas/auth.py

[Ouvrir le fichier](../../src/souplas/schemas/auth.py) — 121 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `AuthInput` | classe | 7–8 | — |
| `PasswordInput` | classe | 11–19 | — |
| `PasswordInput.validate_password` | methode | 16–19 | — |
| `RegisterInput` | classe | 22–32 | — |
| `RegisterInput.trim_display_name` | methode | 28–32 | — |
| `EmailInput` | classe | 35–36 | — |
| `LoginInput` | classe | 39–42 | — |
| `TokenInput` | classe | 45–46 | — |
| `RefreshInput` | classe | 49–50 | — |
| `ResetPasswordInput` | classe | 53–54 | — |
| `MFAConfirmInput` | classe | 57–58 | — |
| `MFAStartInput` | classe | 61–62 | — |
| `MessageResponse` | classe | 65–66 | — |
| `TokenResponse` | classe | 69–74 | — |
| `MeResponse` | classe | 77–85 | — |
| `MFAStartResponse` | classe | 88–89 | — |
| `MFAConfirmResponse` | classe | 92–93 | — |
| `RoleChangeInput` | classe | 96–97 | — |
| `RoleResponse` | classe | 100–104 | — |
| `PermissionResponse` | classe | 107–110 | — |
| `RoleAssignmentResponse` | classe | 113–121 | — |

### src/souplas/schemas/community.py

[Ouvrir le fichier](../../src/souplas/schemas/community.py) — 122 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `CommunityInput` | classe | 14–15 | — |
| `VersionInput` | classe | 18–19 | — |
| `CommentCreate` | classe | 22–32 | — |
| `CommentCreate.parent_pair` | methode | 29–32 | — |
| `CommentUpdate` | classe | 35–36 | — |
| `CommentDelete` | classe | 39–40 | — |
| `CommentModeration` | classe | 43–51 | — |
| `CommentModeration.decision_reason` | methode | 48–51 | — |
| `ReportCreate` | classe | 54–56 | — |
| `ReportResolve` | classe | 59–73 | — |
| `ReportResolve.hide_version` | methode | 66–73 | — |
| `PublicComment` | classe | 76–85 | — |
| `CommentResponse` | classe | 88–96 | — |
| `ReportResponse` | classe | 99–113 | — |
| `CommunityEventResponse` | classe | 116–122 | — |

### src/souplas/schemas/editorial.py

[Ouvrir le fichier](../../src/souplas/schemas/editorial.py) — 132 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `EditorialInput` | classe | 25–26 | — |
| `TranslationContent` | classe | 29–33 | — |
| `PublicationCreate` | classe | 36–38 | — |
| `VersionInput` | classe | 41–42 | — |
| `TranslationCreate` | classe | 45–47 | — |
| `TranslationUpdate` | classe | 50–51 | — |
| `PublicationRestore` | classe | 54–56 | — |
| `PublicationReview` | classe | 59–61 | — |
| `PublicationAction` | classe | 64–65 | — |
| `EditorialResponse` | classe | 68–69 | — |
| `TranslationResponse` | classe | 72–81 | — |
| `PublicationSummary` | classe | 84–98 | — |
| `PublicationResponse` | classe | 101–103 | — |
| `RevisionResponse` | classe | 106–110 | — |
| `EventResponse` | classe | 113–118 | — |
| `PublicPublicationSummary` | classe | 121–127 | — |
| `PublicPublicationResponse` | classe | 130–132 | — |

### src/souplas/schemas/health.py

[Ouvrir le fichier](../../src/souplas/schemas/health.py) — 7 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `HealthResponse` | classe | 6–7 | — |

### src/souplas/schemas/media.py

[Ouvrir le fichier](../../src/souplas/schemas/media.py) — 69 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `MediaMetadata` | classe | 16–20 | — |
| `MediaResponse` | classe | 23–37 | — |
| `MediaPlacement` | classe | 40–46 | — |
| `MediaAttach` | classe | 49–51 | — |
| `AttachedMedia` | classe | 54–65 | — |
| `PublicMedia` | classe | 68–69 | — |

### src/souplas/schemas/newsletter.py

[Ouvrir le fichier](../../src/souplas/schemas/newsletter.py) — 109 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `SubscriptionInput` | classe | 25–35 | — |
| `SubscriptionInput.require_consent` | methode | 32–35 | — |
| `NewsletterTokenInput` | classe | 38–39 | — |
| `CampaignContent` | classe | 42–53 | — |
| `CampaignContent.unique_articles` | methode | 50–53 | — |
| `CampaignUpdate` | classe | 56–57 | — |
| `CampaignCancel` | classe | 60–61 | — |
| `NewsletterArticleResponse` | classe | 64–71 | — |
| `CampaignResponse` | classe | 74–89 | — |
| `SubscriberResponse` | classe | 92–101 | — |
| `NewsletterEventResponse` | classe | 104–109 | — |

### src/souplas/schemas/reporting.py

[Ouvrir le fichier](../../src/souplas/schemas/reporting.py) — 138 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `ReportingInput` | classe | 15–16 | — |
| `ProposalInput` | classe | 19–22 | — |
| `VersionInput` | classe | 25–26 | — |
| `ProposalUpdate` | classe | 29–30 | — |
| `AssignmentInput` | classe | 33–35 | — |
| `ProposalDecision` | classe | 38–42 | — |
| `SourceInput` | classe | 45–48 | — |
| `ReportInput` | classe | 51–55 | — |
| `ReportCreate` | classe | 58–59 | — |
| `ReportUpdate` | classe | 62–63 | — |
| `ReportReview` | classe | 66–68 | — |
| `ReportingResponse` | classe | 71–72 | — |
| `ProposalResponse` | classe | 75–84 | — |
| `ReporterResponse` | classe | 87–89 | — |
| `AssignmentResponse` | classe | 92–100 | — |
| `SourceResponse` | classe | 103–106 | — |
| `ReportSummary` | classe | 109–118 | — |
| `ReportResponse` | classe | 121–123 | — |
| `RevisionResponse` | classe | 126–130 | — |
| `EventResponse` | classe | 133–138 | — |

## Regles des domaines

### src/souplas/domains/__init__.py

[Ouvrir le fichier](../../src/souplas/domains/__init__.py) — 1 lignes.

Ce fichier contient des imports, des declarations de module, un assemblage, ou est vide ; il ne definit pas de classe ni de fonction.

### src/souplas/domains/advertising/__init__.py

[Ouvrir le fichier](../../src/souplas/domains/advertising/__init__.py) — 0 lignes.

Ce fichier contient des imports, des declarations de module, un assemblage, ou est vide ; il ne definit pas de classe ni de fonction.

### src/souplas/domains/advertising/errors.py

[Ouvrir le fichier](../../src/souplas/domains/advertising/errors.py) — 12 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `AdvertisingError` | classe | 1–3 | — |
| `AdvertisingNotFound` | classe | 6–8 | — |
| `AdvertisingVersionConflict` | classe | 11–12 | — |

### src/souplas/domains/advertising/service.py

[Ouvrir le fichier](../../src/souplas/domains/advertising/service.py) — 268 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `AdvertisingService` | classe | 32–201 | — |
| `AdvertisingService.__init__` | methode | 33–34 | — |
| `AdvertisingService._transaction` | methode async | 37–43 | — |
| `AdvertisingService._media` | methode async | 45–55 | — |
| `AdvertisingService._campaign` | methode async | 57–74 | — |
| `AdvertisingService._record` | methode async | 76–92 | — |
| `AdvertisingService._readable_image` | methode async | 94–105 | — |
| `AdvertisingService.create` | methode async | 107–117 | — |
| `AdvertisingService.update` | methode async | 119–131 | — |
| `AdvertisingService.transition` | methode async | 133–167 | — |
| `AdvertisingService.get` | methode async | 169–174 | — |
| `AdvertisingService.events` | methode async | 176–189 | — |
| `AdvertisingService.list_campaigns` | methode async | 191–201 | — |
| `visible` | fonction | 204–214 | — |
| `PublicAdvertisingService` | classe | 217–268 | — |
| `PublicAdvertisingService.__init__` | methode | 218–219 | — |
| `PublicAdvertisingService.placements` | methode async | 221–268 | — |

### src/souplas/domains/analytics/__init__.py

[Ouvrir le fichier](../../src/souplas/domains/analytics/__init__.py) — 0 lignes.

Ce fichier contient des imports, des declarations de module, un assemblage, ou est vide ; il ne definit pas de classe ni de fonction.

### src/souplas/domains/analytics/audit.py

[Ouvrir le fichier](../../src/souplas/domains/analytics/audit.py) — 166 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `AuditService` | classe | 27–166 | — |
| `AuditService.__init__` | methode | 28–29 | — |
| `AuditService.events` | methode async | 31–166 | — |

### src/souplas/domains/analytics/errors.py

[Ouvrir le fichier](../../src/souplas/domains/analytics/errors.py) — 13 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `AnalyticsError` | classe | 1–3 | — |
| `AnalyticsNotFound` | classe | 6–8 | — |
| `AnalyticsVersionConflict` | classe | 11–13 | — |

### src/souplas/domains/analytics/service.py

[Ouvrir le fichier](../../src/souplas/domains/analytics/service.py) — 276 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `AnalyticsService` | classe | 32–276 | — |
| `AnalyticsService.__init__` | methode | 33–34 | — |
| `AnalyticsService._publication` | methode async | 36–54 | — |
| `AnalyticsService._advertisement` | methode async | 56–69 | — |
| `AnalyticsService.receipt` | methode async | 71–100 | — |
| `AnalyticsService._day` | methode async | 102–107 | — |
| `AnalyticsService.record` | methode async | 109–166 | — |
| `AnalyticsService.purge_expired` | methode async | 168–176 | — |
| `AnalyticsService.overview` | methode async | 178–196 | — |
| `AnalyticsService.daily` | methode async | 198–276 | — |

### src/souplas/domains/auth/__init__.py

[Ouvrir le fichier](../../src/souplas/domains/auth/__init__.py) — 1 lignes.

Ce fichier contient des imports, des declarations de module, un assemblage, ou est vide ; il ne definit pas de classe ni de fonction.

### src/souplas/domains/auth/errors.py

[Ouvrir le fichier](../../src/souplas/domains/auth/errors.py) — 40 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `AuthError` | classe | 1–3 | — |
| `InvalidActionToken` | classe | 6–8 | — |
| `MFARequired` | classe | 11–12 | — |
| `MFASetupRequired` | classe | 15–17 | — |
| `MFAAlreadyConfigured` | classe | 20–22 | — |
| `BootstrapRefused` | classe | 25–27 | — |
| `AuthConfigurationError` | classe | 30–32 | — |
| `RateLimited` | classe | 35–40 | — |
| `RateLimited.__init__` | methode | 39–40 | — |

### src/souplas/domains/auth/mail.py

[Ouvrir le fichier](../../src/souplas/domains/auth/mail.py) — 110 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `deliver_smtp` | fonction | 19–45 | — |
| `send_pending_mail` | fonction async | 48–110 | — |

### src/souplas/domains/auth/security.py

[Ouvrir le fichier](../../src/souplas/domains/auth/security.py) — 70 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `utcnow` | fonction | 18–19 | — |
| `new_token` | fonction | 22–23 | — |
| `token_hash` | fonction | 26–27 | — |
| `hash_password` | fonction async | 30–31 | — |
| `verify_password` | fonction async | 34–39 | — |
| `cipher` | fonction | 42–48 | — |
| `encrypt` | fonction | 51–52 | — |
| `decrypt` | fonction | 55–59 | — |
| `totp_counter` | fonction | 62–70 | — |

### src/souplas/domains/auth/service.py

[Ouvrir le fichier](../../src/souplas/domains/auth/service.py) — 621 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `Principal` | classe | 48–50 | — |
| `AuthService` | classe | 53–621 | — |
| `AuthService.__init__` | methode | 54–59 | — |
| `AuthService._event` | methode | 61–68 | — |
| `AuthService._consume_limit` | methode async | 70–86 | — |
| `AuthService.rate_limit` | methode async | 88–92 | — |
| `AuthService._reader_role` | methode async | 94–98 | — |
| `AuthService._issue_action` | methode async | 100–141 | — |
| `AuthService.register` | methode async | 143–175 | — |
| `AuthService.request_action` | methode async | 177–194 | — |
| `AuthService._action` | methode async | 196–216 | — |
| `AuthService.verify_email` | methode async | 218–226 | — |
| `AuthService.reset_password` | methode async | 228–246 | — |
| `AuthService._needs_mfa` | methode async | 248–262 | — |
| `AuthService._check_mfa` | methode async | 264–282 | — |
| `AuthService._new_session` | methode async | 284–317 | — |
| `AuthService.login` | methode async | 319–361 | — |
| `AuthService.refresh` | methode async | 363–400 | — |
| `AuthService._principal` | methode async | 402–416 | — |
| `AuthService.authenticate` | methode async | 418–429 | — |
| `AuthService._revoke_sessions` | methode async | 431–439 | — |
| `AuthService.logout` | methode async | 441–452 | — |
| `AuthService.me` | methode async | 454–475 | — |
| `AuthService.start_mfa` | methode async | 477–506 | — |
| `AuthService.confirm_mfa` | methode async | 508–538 | — |
| `AuthService.authorize` | methode async | 540–544 | — |
| `AuthService.roles` | methode async | 546–549 | — |
| `AuthService.permissions` | methode async | 551–554 | — |
| `AuthService.change_role` | methode async | 556–579 | — |
| `AuthService.bootstrap_admin` | methode async | 581–621 | — |

### src/souplas/domains/community/__init__.py

[Ouvrir le fichier](../../src/souplas/domains/community/__init__.py) — 0 lignes.

Ce fichier contient des imports, des declarations de module, un assemblage, ou est vide ; il ne definit pas de classe ni de fonction.

### src/souplas/domains/community/errors.py

[Ouvrir le fichier](../../src/souplas/domains/community/errors.py) — 16 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `CommunityError` | classe | 1–3 | — |
| `CommunityNotFound` | classe | 6–8 | — |
| `CommunityVersionConflict` | classe | 11–12 | — |
| `DuplicateReport` | classe | 15–16 | — |

### src/souplas/domains/community/public.py

[Ouvrir le fichier](../../src/souplas/domains/community/public.py) — 109 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `live_revision` | fonction async | 14–27 | — |
| `visible_comments` | fonction | 30–63 | — |
| `PublicCommunityService` | classe | 66–109 | — |
| `PublicCommunityService.__init__` | methode | 67–68 | — |
| `PublicCommunityService.get` | methode async | 70–75 | — |
| `PublicCommunityService.list_comments` | methode async | 77–109 | — |

### src/souplas/domains/community/service.py

[Ouvrir le fichier](../../src/souplas/domains/community/service.py) — 430 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `CommunityService` | classe | 43–430 | — |
| `CommunityService.__init__` | methode | 44–46 | — |
| `CommunityService._transaction` | methode async | 49–65 | — |
| `CommunityService._throttle` | methode async | 67–88 | — |
| `CommunityService._publication` | methode async | 90–97 | — |
| `CommunityService._comment` | methode async | 99–112 | — |
| `CommunityService._version` | methode | 115–117 | — |
| `CommunityService._own` | methode | 120–122 | — |
| `CommunityService._visible` | methode async | 124–126 | — |
| `CommunityService._record` | methode async | 128–144 | — |
| `CommunityService._record_report` | methode async | 146–162 | — |
| `CommunityService.create` | methode async | 164–199 | — |
| `CommunityService.get_own` | methode async | 201–205 | — |
| `CommunityService.own_comments` | methode async | 207–217 | — |
| `CommunityService.update` | methode async | 219–235 | — |
| `CommunityService.delete` | methode async | 237–248 | — |
| `CommunityService._moderate` | methode async | 250–289 | — |
| `CommunityService.moderate` | methode async | 291–295 | — |
| `CommunityService.moderation_comments` | methode async | 297–317 | — |
| `CommunityService.comment_events` | methode async | 319–331 | — |
| `CommunityService.report` | methode async | 333–355 | — |
| `CommunityService.reports` | methode async | 357–371 | — |
| `CommunityService._report` | methode async | 373–385 | — |
| `CommunityService.resolve` | methode async | 387–416 | — |
| `CommunityService.report_events` | methode async | 418–430 | — |

### src/souplas/domains/editorial/__init__.py

[Ouvrir le fichier](../../src/souplas/domains/editorial/__init__.py) — 0 lignes.

Ce fichier contient des imports, des declarations de module, un assemblage, ou est vide ; il ne definit pas de classe ni de fonction.

### src/souplas/domains/editorial/errors.py

[Ouvrir le fichier](../../src/souplas/domains/editorial/errors.py) — 20 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `EditorialError` | classe | 1–3 | — |
| `EditorialNotFound` | classe | 6–8 | — |
| `EditorialVersionConflict` | classe | 11–12 | — |
| `EditorialSlugConflict` | classe | 15–16 | — |
| `EditorialInvalidReport` | classe | 19–20 | — |

### src/souplas/domains/editorial/public.py

[Ouvrir le fichier](../../src/souplas/domains/editorial/public.py) — 109 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `PublicPublicationService` | classe | 19–109 | — |
| `PublicPublicationService.__init__` | methode | 20–21 | — |
| `PublicPublicationService._query` | methode | 24–41 | — |
| `PublicPublicationService.list_publications` | methode async | 43–62 | — |
| `PublicPublicationService.get` | methode async | 64–109 | — |

### src/souplas/domains/editorial/service.py

[Ouvrir le fichier](../../src/souplas/domains/editorial/service.py) — 771 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `EditorialService` | classe | 50–771 | — |
| `EditorialService.__init__` | methode | 51–53 | — |
| `EditorialService._transaction` | methode async | 56–75 | — |
| `EditorialService._publication` | methode async | 77–83 | — |
| `EditorialService._mutable` | methode | 86–90 | — |
| `EditorialService._edited` | methode | 93–96 | — |
| `EditorialService._translations` | methode async | 98–104 | — |
| `EditorialService._response` | methode async | 106–125 | — |
| `EditorialService._media` | methode async | 127–149 | — |
| `EditorialService._active_media` | methode async | 151–154 | — |
| `EditorialService.attach_media` | methode async | 156–180 | — |
| `EditorialService.update_media` | methode async | 182–209 | — |
| `EditorialService.detach_media` | methode async | 211–241 | — |
| `EditorialService._record` | methode async | 243–268 | — |
| `EditorialService._insert_translation` | methode async | 270–285 | — |
| `EditorialService.create` | methode async | 287–343 | — |
| `EditorialService.get` | methode async | 345–347 | — |
| `EditorialService.list_publications` | methode async | 349–410 | — |
| `EditorialService.translation` | methode async | 412–425 | — |
| `EditorialService.add_translation` | methode async | 427–461 | — |
| `EditorialService.update_translation` | methode async | 463–492 | — |
| `EditorialService.revisions` | methode async | 494–508 | — |
| `EditorialService.revision` | methode async | 510–523 | — |
| `EditorialService.events` | methode async | 525–539 | — |
| `EditorialService.restore` | methode async | 541–606 | — |
| `EditorialService.submit` | methode async | 608–620 | — |
| `EditorialService.review` | methode async | 622–662 | — |
| `EditorialService.publish` | methode async | 664–731 | — |
| `EditorialService.reopen` | methode async | 733–746 | — |
| `EditorialService.withdraw` | methode async | 748–771 | — |

### src/souplas/domains/identity/__init__.py

[Ouvrir le fichier](../../src/souplas/domains/identity/__init__.py) — 1 lignes.

Ce fichier contient des imports, des declarations de module, un assemblage, ou est vide ; il ne definit pas de classe ni de fonction.

### src/souplas/domains/identity/rbac.py

[Ouvrir le fichier](../../src/souplas/domains/identity/rbac.py) — 159 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `PermissionCode` | classe | 10–51 | — |
| `PermissionDenied` | classe | 54–55 | — |
| `IdentityNotFound` | classe | 58–59 | — |
| `RoleAlreadyAssigned` | classe | 62–63 | — |
| `RoleAssignmentNotFound` | classe | 66–67 | — |
| `get_permissions` | fonction async | 70–85 | — |
| `has_permission` | fonction async | 88–89 | — |
| `require_permission` | fonction async | 92–94 | — |
| `_lock_target` | fonction async | 97–113 | — |
| `assign_role` | fonction async | 116–136 | — |
| `revoke_role` | fonction async | 139–159 | — |

### src/souplas/domains/media/__init__.py

[Ouvrir le fichier](../../src/souplas/domains/media/__init__.py) — 0 lignes.

Ce fichier contient des imports, des declarations de module, un assemblage, ou est vide ; il ne definit pas de classe ni de fonction.

### src/souplas/domains/media/errors.py

[Ouvrir le fichier](../../src/souplas/domains/media/errors.py) — 23 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `MediaError` | classe | 1–3 | — |
| `MediaNotFound` | classe | 6–8 | — |
| `MediaInvalid` | classe | 11–13 | — |
| `MediaTooLarge` | classe | 16–18 | — |
| `MediaUnavailable` | classe | 21–23 | — |

### src/souplas/domains/media/service.py

[Ouvrir le fichier](../../src/souplas/domains/media/service.py) — 208 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `MediaService` | classe | 25–173 | — |
| `MediaService.__init__` | methode | 26–29 | — |
| `MediaService._transaction` | methode async | 32–45 | — |
| `MediaService.readable_asset` | methode async | 47–62 | — |
| `MediaService.upload` | methode async | 64–108 | — |
| `MediaService.get` | methode async | 110–112 | — |
| `MediaService.list_assets` | methode async | 114–129 | — |
| `MediaService.preview` | methode async | 131–137 | — |
| `MediaService.archive` | methode async | 139–173 | — |
| `PublicMediaService` | classe | 176–208 | — |
| `PublicMediaService.__init__` | methode | 177–179 | — |
| `PublicMediaService.content` | methode async | 181–208 | — |

### src/souplas/domains/media/storage.py

[Ouvrir le fichier](../../src/souplas/domains/media/storage.py) — 110 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `PreparedImage` | classe | 15–21 | — |
| `prepare_image` | fonction | 24–67 | — |
| `LocalMediaStorage` | classe | 70–110 | — |
| `LocalMediaStorage.__init__` | methode | 71–72 | — |
| `LocalMediaStorage.path` | methode | 74–84 | — |
| `LocalMediaStorage.write` | methode | 86–96 | — |
| `LocalMediaStorage.remove_failed_upload` | methode | 98–100 | — |
| `LocalMediaStorage.read` | methode | 102–110 | — |

### src/souplas/domains/newsletter/__init__.py

[Ouvrir le fichier](../../src/souplas/domains/newsletter/__init__.py) — 0 lignes.

Ce fichier contient des imports, des declarations de module, un assemblage, ou est vide ; il ne definit pas de classe ni de fonction.

### src/souplas/domains/newsletter/errors.py

[Ouvrir le fichier](../../src/souplas/domains/newsletter/errors.py) — 17 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `NewsletterError` | classe | 1–3 | — |
| `NewsletterNotFound` | classe | 6–8 | — |
| `NewsletterVersionConflict` | classe | 11–12 | — |
| `NewsletterInvalidToken` | classe | 15–17 | — |

### src/souplas/domains/newsletter/mail.py

[Ouvrir le fichier](../../src/souplas/domains/newsletter/mail.py) — 213 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `discard` | fonction | 27–29 | — |
| `_claim` | fonction async | 32–150 | — |
| `send_newsletter_mail` | fonction async | 153–213 | — |

### src/souplas/domains/newsletter/service.py

[Ouvrir le fichier](../../src/souplas/domains/newsletter/service.py) — 352 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `NewsletterService` | classe | 40–352 | — |
| `NewsletterService.__init__` | methode | 41–42 | — |
| `NewsletterService._transaction` | methode async | 45–51 | — |
| `NewsletterService._campaign` | methode async | 53–57 | — |
| `NewsletterService._version` | methode | 60–62 | — |
| `NewsletterService._articles` | methode async | 64–71 | — |
| `NewsletterService._response` | methode async | 73–85 | — |
| `NewsletterService._record` | methode async | 87–106 | — |
| `NewsletterService._live` | methode async | 108–131 | — |
| `NewsletterService._content` | methode async | 133–150 | — |
| `NewsletterService.create` | methode async | 152–160 | — |
| `NewsletterService.update` | methode async | 162–178 | — |
| `NewsletterService.get` | methode async | 180–182 | — |
| `NewsletterService.list_campaigns` | methode async | 184–196 | — |
| `NewsletterService.queue` | methode async | 198–277 | — |
| `NewsletterService.cancel` | methode async | 279–302 | — |
| `NewsletterService.events` | methode async | 304–316 | — |
| `NewsletterService.subscribers` | methode async | 318–337 | — |
| `NewsletterService.subscription_events` | methode async | 339–352 | — |

### src/souplas/domains/newsletter/subscriptions.py

[Ouvrir le fichier](../../src/souplas/domains/newsletter/subscriptions.py) — 222 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `SubscriptionService` | classe | 20–222 | — |
| `SubscriptionService.__init__` | methode | 21–22 | — |
| `SubscriptionService.action_url` | methode | 24–26 | — |
| `SubscriptionService._event` | methode async | 28–43 | — |
| `SubscriptionService._discard` | methode async | 45–59 | — |
| `SubscriptionService._mail` | methode | 61–82 | — |
| `SubscriptionService.subscribe` | methode async | 84–146 | — |
| `SubscriptionService.confirm` | methode async | 148–195 | — |
| `SubscriptionService.unsubscribe` | methode async | 197–222 | — |

### src/souplas/domains/reporting/__init__.py

[Ouvrir le fichier](../../src/souplas/domains/reporting/__init__.py) — 0 lignes.

Ce fichier contient des imports, des declarations de module, un assemblage, ou est vide ; il ne definit pas de classe ni de fonction.

### src/souplas/domains/reporting/errors.py

[Ouvrir le fichier](../../src/souplas/domains/reporting/errors.py) — 13 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `ReportingError` | classe | 1–3 | — |
| `ReportingNotFound` | classe | 6–8 | — |
| `ReportingInvalid` | classe | 11–13 | — |

### src/souplas/domains/reporting/service.py

[Ouvrir le fichier](../../src/souplas/domains/reporting/service.py) — 579 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `ReportingService` | classe | 48–579 | — |
| `ReportingService.__init__` | methode | 49–51 | — |
| `ReportingService.reporters` | methode async | 53–79 | — |
| `ReportingService._lock_users` | methode async | 81–88 | — |
| `ReportingService._read_access` | methode async | 90–95 | — |
| `ReportingService._assigned` | methode | 97–102 | — |
| `ReportingService._proposal` | methode async | 104–110 | — |
| `ReportingService._assignment` | methode async | 112–118 | — |
| `ReportingService._version` | methode | 121–123 | — |
| `ReportingService._event` | methode | 125–136 | — |
| `ReportingService._visible_proposal` | methode async | 138–145 | — |
| `ReportingService.list_proposals` | methode async | 147–166 | — |
| `ReportingService.get_proposal` | methode async | 168–174 | — |
| `ReportingService.create_proposal` | methode async | 176–184 | — |
| `ReportingService.update_proposal` | methode async | 186–207 | — |
| `ReportingService.submit_proposal` | methode async | 209–225 | — |
| `ReportingService._assign` | methode async | 227–262 | — |
| `ReportingService.decide_proposal` | methode async | 264–302 | — |
| `ReportingService.reassign` | methode async | 304–323 | — |
| `ReportingService.assignments` | methode async | 325–338 | — |
| `ReportingService.events` | methode async | 340–355 | — |
| `ReportingService._report` | methode async | 357–370 | — |
| `ReportingService._own_report` | methode async | 372–375 | — |
| `ReportingService._visible_report` | methode async | 377–379 | — |
| `ReportingService._response` | methode async | 381–391 | — |
| `ReportingService._snapshot` | methode async | 393–405 | — |
| `ReportingService._sources` | methode async | 407–420 | — |
| `ReportingService.list_reports` | methode async | 422–438 | — |
| `ReportingService.get_report` | methode async | 440–446 | — |
| `ReportingService.create_report` | methode async | 448–477 | — |
| `ReportingService.update_report` | methode async | 479–500 | — |
| `ReportingService.submit_report` | methode async | 502–529 | — |
| `ReportingService.review_report` | methode async | 531–562 | — |
| `ReportingService.revisions` | methode async | 564–579 | — |

## Tables ORM

### src/souplas/models/__init__.py

[Ouvrir le fichier](../../src/souplas/models/__init__.py) — 103 lignes.

Ce fichier contient des imports, des declarations de module, un assemblage, ou est vide ; il ne definit pas de classe ni de fonction.

Ce fichier importe les modeles et declare les index temporels utilises pour l audit.

### src/souplas/models/advertising.py

[Ouvrir le fichier](../../src/souplas/models/advertising.py) — 97 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `Advertisement` | classe | 21–72 | — |
| `AdvertisementEvent` | classe | 75–97 | — |

### src/souplas/models/analytics.py

[Ouvrir le fichier](../../src/souplas/models/analytics.py) — 108 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `AnalyticsReceipt` | classe | 22–57 | — |
| `AnalyticsDailyCount` | classe | 60–108 | — |

### src/souplas/models/auth.py

[Ouvrir le fichier](../../src/souplas/models/auth.py) — 118 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `AuthSession` | classe | 20–38 | — |
| `AuthActionToken` | classe | 41–55 | — |
| `AuthMFA` | classe | 58–67 | — |
| `MFARecoveryCode` | classe | 70–78 | — |
| `AuthThrottle` | classe | 81–88 | — |
| `AuthEvent` | classe | 91–100 | — |
| `AuthMail` | classe | 103–118 | — |

### src/souplas/models/community.py

[Ouvrir le fichier](../../src/souplas/models/community.py) — 210 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `Comment` | classe | 22–107 | — |
| `CommentEvent` | classe | 110–134 | — |
| `CommentReport` | classe | 137–185 | — |
| `ReportEvent` | classe | 188–210 | — |

### src/souplas/models/editorial.py

[Ouvrir le fichier](../../src/souplas/models/editorial.py) — 195 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `Publication` | classe | 22–87 | — |
| `PublicationTranslation` | classe | 90–113 | — |
| `PublicationRevision` | classe | 116–134 | — |
| `PublicationEvent` | classe | 137–168 | — |
| `LiveTranslation` | classe | 171–195 | — |

### src/souplas/models/identity.py

[Ouvrir le fichier](../../src/souplas/models/identity.py) — 167 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `UserStatus` | classe | 23–28 | — |
| `User` | classe | 31–66 | — |
| `UserProfile` | classe | 69–82 | — |
| `Role` | classe | 85–101 | — |
| `Permission` | classe | 104–114 | — |
| `UserRole` | classe | 117–152 | — |
| `RolePermission` | classe | 155–167 | — |

### src/souplas/models/media.py

[Ouvrir le fichier](../../src/souplas/models/media.py) — 156 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `MediaAsset` | classe | 22–60 | — |
| `MediaEvent` | classe | 63–81 | — |
| `PublicationMedia` | classe | 84–118 | — |
| `LiveMedia` | classe | 121–156 | — |

### src/souplas/models/newsletter.py

[Ouvrir le fichier](../../src/souplas/models/newsletter.py) — 220 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `NewsletterSubscriber` | classe | 22–49 | — |
| `NewsletterConfirmation` | classe | 52–62 | — |
| `NewsletterSubscriberEvent` | classe | 65–87 | — |
| `NewsletterCampaign` | classe | 90–113 | — |
| `NewsletterArticle` | classe | 116–140 | — |
| `NewsletterCampaignEvent` | classe | 143–165 | — |
| `NewsletterDelivery` | classe | 168–220 | — |

### src/souplas/models/reporting.py

[Ouvrir le fichier](../../src/souplas/models/reporting.py) — 161 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `ProposalStatus` | classe | 13–17 | — |
| `ReportStatus` | classe | 20–24 | — |
| `Proposal` | classe | 27–44 | — |
| `ReportingAssignment` | classe | 47–76 | — |
| `Report` | classe | 79–102 | — |
| `ReportSource` | classe | 105–120 | — |
| `ReportRevision` | classe | 123–141 | — |
| `ReportingEvent` | classe | 144–161 | — |

## Migrations

### migrations/env.py

[Ouvrir le fichier](../../migrations/env.py) — 70 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `run_migrations_offline` | fonction | 23–33 | — |
| `do_run_migrations` | fonction | 36–45 | — |
| `run_async_migrations` | fonction async | 48–56 | — |
| `run_migrations_online` | fonction | 59–64 | — |

### migrations/versions/0001_identity_rbac.py

[Ouvrir le fichier](../../migrations/versions/0001_identity_rbac.py) — 184 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `upgrade` | fonction | 19–172 | — |
| `downgrade` | fonction | 175–184 | — |

### migrations/versions/0002_rbac_catalog.py

[Ouvrir le fichier](../../migrations/versions/0002_rbac_catalog.py) — 68 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `upgrade` | fonction | 34–62 | — |
| `downgrade` | fonction | 65–68 | — |

### migrations/versions/0003_authentication.py

[Ouvrir le fichier](../../migrations/versions/0003_authentication.py) — 164 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `upgrade` | fonction | 20–146 | — |
| `downgrade` | fonction | 149–164 | — |

### migrations/versions/0004_reporters_reports.py

[Ouvrir le fichier](../../migrations/versions/0004_reporters_reports.py) — 364 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `seed_permissions` | fonction | 29–48 | — |
| `upgrade` | fonction | 51–325 | — |
| `downgrade` | fonction | 328–363 | — |

### migrations/versions/0005_publications_revisions.py

[Ouvrir le fichier](../../migrations/versions/0005_publications_revisions.py) — 317 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `seed_permissions` | fonction | 26–45 | — |
| `upgrade` | fonction | 48–292 | — |
| `downgrade` | fonction | 295–316 | — |

### migrations/versions/0006_editorial_workflow.py

[Ouvrir le fichier](../../migrations/versions/0006_editorial_workflow.py) — 179 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `upgrade` | fonction | 34–147 | — |
| `downgrade` | fonction | 150–178 | — |

### migrations/versions/0007_media_private_media_library_and_versioned_.py

[Ouvrir le fichier](../../migrations/versions/0007_media_private_media_library_and_versioned_.py) — 350 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `install_guards` | fonction | 26–119 | — |
| `upgrade` | fonction | 122–320 | — |
| `downgrade` | fonction | 323–349 | — |

### migrations/versions/0008_community_comments_reports_and_immutable_.py

[Ouvrir le fichier](../../migrations/versions/0008_community_comments_reports_and_immutable_.py) — 488 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `install_guards` | fonction | 20–134 | — |
| `upgrade` | fonction | 137–454 | — |
| `downgrade` | fonction | 457–488 | — |

### migrations/versions/0009_newsletter_newsletter_subscriptions_campaigns_and_.py

[Ouvrir le fichier](../../migrations/versions/0009_newsletter_newsletter_subscriptions_campaigns_and_.py) — 553 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `install_guards` | fonction | 20–154 | — |
| `upgrade` | fonction | 157–518 | — |
| `downgrade` | fonction | 521–552 | — |

### migrations/versions/0010_operations_advertising_activity_counters_and_.py

[Ouvrir le fichier](../../migrations/versions/0010_operations_advertising_activity_counters_and_.py) — 503 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `upgrade` | fonction | 20–325 | — |
| `downgrade` | fonction | 328–380 | — |
| `install` | fonction | 383–503 | — |

## Scripts locaux

### scripts/configure_auth.py

[Ouvrir le fichier](../../scripts/configure_auth.py) — 34 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `main` | fonction | 9–30 | — |

### scripts/diagnose_database.py

[Ouvrir le fichier](../../scripts/diagnose_database.py) — 124 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `main` | fonction | 15–87 | — |
| `probe_targets` | fonction async | 90–120 | — |

## Tests

### tests/conftest.py

[Ouvrir le fichier](../../tests/conftest.py) — 165 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `AuthDatabase` | classe | 34–50 | — |
| `AuthDatabase.service` | methode async | 40–42 | — |
| `AuthDatabase.latest_token` | methode async | 44–50 | — |
| `ReportingActor` | classe | 54–60 | — |
| `ReportingActor.headers` | methode | 59–60 | — |
| `ReportingActors` | classe | 64–69 | — |
| `reporting_actors` | fonction async | 73–114 | — |
| `auth_db` | fonction async | 118–165 | — |

### tests/test_auth.py

[Ouvrir le fichier](../../tests/test_auth.py) — 418 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `registered` | fonction async | 36–42 | — |
| `active` | fonction async | 45–50 | — |
| `enroll_admin` | fonction async | 53–63 | — |
| `test_registration_pending_profile_reader_hash_and_encrypted_mail` | fonction async | 66–97 | — |
| `test_duplicate_registration_preserves_credentials` | fonction async | 100–107 | — |
| `test_verification_single_use_and_activation` | fonction async | 110–124 | — |
| `test_expired_and_wrong_purpose_tokens_denied` | fonction async | 127–138 | — |
| `test_resend_invalidates_old_link_and_unknown_email_generic` | fonction async | 141–152 | — |
| `test_login_case_insensitive_and_me_with_hash_only_sessions` | fonction async | 155–178 | — |
| `test_inactive_user_cannot_login_or_reuse_session` | fonction async | 184–197 | — |
| `test_bad_credentials_and_throttle_survive_failure` | fonction async | 200–217 | — |
| `test_refresh_rotates_and_replay_revokes_family` | fonction async | 220–239 | — |
| `test_expired_tokens_and_logout` | fonction async | 242–263 | — |
| `test_reset_password_single_use_and_revokes_all_sessions` | fonction async | 266–282 | — |
| `test_bootstrap_admin_requires_mfa_and_refuses_second_admin` | fonction async | 285–302 | — |
| `test_mfa_encrypted_replay_recovery_single_use_and_admin_rbac` | fonction async | 305–331 | — |
| `test_admin_role_changes_enforce_mfa_and_live_revocation` | fonction async | 334–350 | — |
| `test_me_requires_own_profile_permission` | fonction async | 353–363 | — |
| `test_missing_encryption_key_rolls_back_registration` | fonction async | 366–372 | — |
| `test_pending_verification_cannot_reactivate_suspended_account` | fonction async | 375–389 | — |
| `test_bootstrap_cannot_promote_existing_registered_account` | fonction async | 392–396 | — |
| `test_downgrade_refuses_to_destroy_authentication_audit` | fonction async | 399–418 | — |
| `test_downgrade_refuses_to_destroy_authentication_audit.<local>.downgrade` | fonction locale | 408–414 | — |

### tests/test_auth_api.py

[Ouvrir le fichier](../../tests/test_auth_api.py) — 224 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `client` | fonction async | 19–36 | — |
| `client.<local>.service_override` | fonction locale async | 24–26 | — |
| `client.<local>.no_external_delivery` | fonction locale async | 28–29 | — |
| `signup` | fonction async | 39–53 | — |
| `test_http_registration_login_me_refresh_logout` | fonction async | 56–77 | — |
| `test_http_duplicates_unknown_email_and_bad_credentials_are_generic` | fonction async | 80–103 | — |
| `test_http_validation_never_echoes_password_and_rejects_privilege_fields` | fonction async | 106–130 | — |
| `test_http_user_header_cannot_impersonate_and_no_public_bootstrap` | fonction async | 133–139 | — |
| `test_http_internal_mfa_and_protected_role_changes` | fonction async | 142–190 | — |
| `test_http_password_reset_invalidates_session` | fonction async | 193–216 | — |
| `test_http_rate_limit_returns_retry_after` | fonction async | 219–224 | — |

### tests/test_auth_mail.py

[Ouvrir le fichier](../../tests/test_auth_mail.py) — 101 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `test_smtp_uses_starttls_and_sends_without_logging` | fonction | 15–31 | — |
| `test_smtp_tls_checks_certificates_and_authenticates` | fonction | 34–52 | — |
| `test_mail_queue_scrubs_delivered_payload_and_keeps_safe_failures` | fonction async | 56–80 | — |
| `test_mail_queue_scrubs_delivered_payload_and_keeps_safe_failures.<local>.fake_delivery` | fonction locale | 63–66 | — |
| `test_expired_mail_discarded_without_delivery` | fonction async | 83–101 | — |

### tests/test_auth_security.py

[Ouvrir le fichier](../../tests/test_auth_security.py) — 97 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `test_password_is_argon2_and_verifies` | fonction async | 24–30 | — |
| `test_encryption_round_trip_and_wrong_key` | fonction | 33–42 | — |
| `test_totp_window_and_replay` | fonction | 45–53 | — |
| `test_registration_password_policy` | fonction | 57–61 | — |
| `test_registration_cannot_choose_role` | fonction | 64–73 | — |
| `test_tokens_only_match_their_hash` | fonction | 76–78 | — |
| `test_auth_key_setup_preserves_existing_key_and_does_not_print_it` | fonction | 81–97 | — |

### tests/test_community.py

[Ouvrir le fichier](../../tests/test_community.py) — 793 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `article` | fonction async | 43–44 | — |
| `comment` | fonction async | 47–55 | — |
| `moderate` | fonction async | 58–72 | — |
| `visible` | fonction async | 75–83 | — |
| `test_premoderation_public_privacy_and_name_snapshot` | fonction async | 86–126 | — |
| `test_draft_missing_article_and_unpublished_language_cannot_be_commented` | fonction async | 129–144 | — |
| `test_edits_require_new_review_and_preserve_every_body` | fonction async | 148–189 | — |
| `test_logical_deletion_is_irreversible_and_keeps_audit` | fonction async | 192–232 | — |
| `test_editor_and_admin_cannot_approve_their_own_comments` | fonction async | 235–251 | — |
| `test_non_moderators_cannot_read_queues_audit_or_make_decisions` | fonction async | 255–274 | — |
| `test_authorization_is_rechecked_for_every_comment_write` | fonction async | 278–314 | — |
| `test_replies_require_current_visible_root_in_same_scope` | fonction async | 317–355 | — |
| `test_edit_or_delete_parent_hides_replies_and_pending_reply_cannot_be_approved` | fonction async | 358–384 | — |
| `test_withdraw_hides_discussion_but_author_can_still_delete` | fonction async | 387–415 | — |
| `test_reopening_keeps_live_discussion_and_original_article_revision` | fonction async | 418–434 | — |
| `test_reporting_requires_visible_current_other_author_and_is_unique_per_revision` | fonction async | 437–483 | — |
| `test_resolver_cannot_be_reporter_or_comment_author` | fonction async | 486–506 | — |
| `test_resolution_and_hide_are_atomic_and_history_retains_reported_text` | fonction async | 509–562 | — |
| `test_old_report_cannot_hide_a_new_comment_revision` | fonction async | 565–605 | — |
| `test_failure_during_resolution_rolls_back_hide_and_both_audits` | fonction async | 608–647 | — |
| `test_creation_failure_rolls_back_comment_audit_and_throttle` | fonction async | 650–679 | — |
| `test_rate_limit_separates_actions_preserves_delete_and_expires` | fonction async | 682–714 | — |
| `test_inactive_author_is_hidden_and_cannot_be_approved` | fonction async | 717–740 | — |
| `test_postgresql_preserves_origins_and_moderation_history` | fonction async | 758–775 | — |
| `test_downgrade_refuses_to_destroy_comments_and_audit` | fonction async | 778–793 | — |
| `test_downgrade_refuses_to_destroy_comments_and_audit.<local>.check` | fonction locale | 785–791 | — |

### tests/test_community_api.py

[Ouvrir le fichier](../../tests/test_community_api.py) — 272 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `client` | fonction async | 19–33 | — |
| `client.<local>.auth_override` | fonction locale async | 22–24 | — |
| `client.<local>.public_override` | fonction locale async | 26–28 | — |
| `article` | fonction async | 37–38 | — |
| `test_http_comment_review_reply_report_resolution_and_private_history` | fonction async | 41–147 | — |
| `test_http_stale_versions_duplicate_reports_and_rate_limit` | fonction async | 150–205 | — |
| `test_http_rejects_invalid_inputs_without_echoing_body` | fonction async | 249–263 | — |
| `test_http_public_pagination_and_language_validation` | fonction async | 267–272 | — |

### tests/test_config.py

[Ouvrir le fichier](../../tests/test_config.py) — 13 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `test_environment_database_url_overrides_dotenv` | fonction | 7–13 | — |

### tests/test_editorial.py

[Ouvrir le fichier](../../tests/test_editorial.py) — 767 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `accepted_report` | fonction async | 46–58 | — |
| `publication` | fonction async | 61–76 | — |
| `test_multilingual_publication_and_complete_revision_history` | fonction async | 79–153 | — |
| `test_restoration_creates_new_version_without_erasing_later_translations` | fonction async | 156–222 | — |
| `test_only_accepted_report_revision_can_be_used_once` | fonction async | 225–266 | — |
| `test_slug_uniqueness_and_conflicts_are_atomic_for_create_edit_and_restore` | fonction async | 269–354 | — |
| `test_stale_versions_and_unknown_language_or_revision_do_not_overwrite` | fonction async | 357–426 | — |
| `test_reader_and_reporters_cannot_access_or_modify_editorial_material` | fonction async | 429–490 | — |
| `test_live_mfa_session_account_and_role_revocations_are_enforced` | fonction async | 493–555 | — |
| `test_create_requires_source_access_and_restore_requires_both_grants` | fonction async | 558–609 | — |
| `test_database_preserves_history_origin_and_constraints` | fonction async | 612–656 | — |
| `test_failed_snapshot_rolls_back_translation_version_and_audit` | fonction async | 659–692 | — |
| `test_editorial_migration_preserves_grants_and_refuses_data_loss` | fonction async | 695–729 | — |
| `test_editorial_migration_preserves_grants_and_refuses_data_loss.<local>.check_migration` | fonction locale | 712–721 | — |
| `test_editorial_list_filters_language_source_and_paginates` | fonction async | 732–767 | — |

### tests/test_editorial_api.py

[Ouvrir le fichier](../../tests/test_editorial_api.py) — 333 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `client` | fonction async | 18–35 | — |
| `client.<local>.service_override` | fonction locale async | 21–23 | — |
| `client.<local>.public_override` | fonction locale async | 27–29 | — |
| `test_http_multilingual_edit_restore_and_revisions` | fonction async | 38–146 | — |
| `test_http_editorial_access_and_untrusted_author_or_status_fields` | fonction async | 149–173 | — |
| `test_http_editorial_validates_languages_slugs_and_empty_text` | fonction async | 188–206 | — |
| `test_http_editorial_validates_filters_and_pagination` | fonction async | 210–216 | — |
| `test_http_editorial_restoration_requires_version_and_reason` | fonction async | 219–231 | — |
| `test_http_workflow_and_public_multilingual_content` | fonction async | 234–317 | — |
| `test_http_publication_public_filters_validated` | fonction async | 321–322 | — |
| `test_http_workflow_rejects_anonymous_and_missing_version` | fonction async | 326–333 | — |

### tests/test_editorial_workflow.py

[Ouvrir le fichier](../../tests/test_editorial_workflow.py) — 534 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `approved` | fonction async | 31–42 | — |
| `released` | fonction async | 45–50 | — |
| `test_release_requires_approval_and_preserves_decision_history` | fonction async | 53–111 | — |
| `test_drafts_and_approved_articles_are_not_public` | fonction async | 114–122 | — |
| `test_workflow_checks_rbac_before_mutation` | fonction async | 126–148 | — |
| `test_editor_cannot_publish_or_withdraw` | fonction async | 151–166 | — |
| `test_corrections_require_resubmission_and_keep_rejection_reason` | fonction async | 169–214 | — |
| `test_historical_contributor_cannot_review_even_with_admin_role` | fonction async | 217–250 | — |
| `test_submitter_cannot_approve_another_authors_article` | fonction async | 253–266 | — |
| `test_reopen_keeps_last_release_until_new_approval_and_publish` | fonction async | 269–338 | — |
| `test_withdraw_hides_release_and_reopen_requires_new_approval` | fonction async | 341–371 | — |
| `test_workflow_rejects_stale_versions_and_double_decisions` | fonction async | 374–399 | — |
| `test_decision_rechecks_live_authorization` | fonction async | 403–446 | — |
| `test_release_changes_roll_back_with_history_failure` | fonction async | 450–483 | — |
| `test_live_slug_collision_rolls_back_publication` | fonction async | 486–513 | — |
| `test_database_release_guard_rejects_draft_and_changed_content` | fonction async | 516–534 | — |

### tests/test_health.py

[Ouvrir le fichier](../../tests/test_health.py) — 40 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `test_liveness` | fonction async | 12–18 | — |
| `test_readiness` | fonction async | 22–40 | — |
| `test_readiness.<local>.override_session` | fonction locale async | 27–28 | — |

### tests/test_media.py

[Ouvrir le fichier](../../tests/test_media.py) — 694 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `image_bytes` | fonction | 45–49 | — |
| `settings` | fonction | 52–55 | — |
| `test_supported_images_are_decoded_and_reencoded` | fonction | 62–68 | — |
| `test_invalid_files_are_rejected` | fonction | 83–85 | — |
| `test_orientation_is_applied_and_private_metadata_stripped` | fonction | 88–106 | — |
| `test_image_limits_and_animation_are_rejected` | fonction | 109–118 | — |
| `test_storage_rejects_paths_and_untrusted_names` | fonction | 125–127 | — |
| `test_storage_detects_missing_or_altered_files` | fonction | 130–143 | — |
| `upload_image` | fonction async | 146–162 | — |
| `attached_article` | fonction async | 165–182 | — |
| `publish_article` | fonction async | 185–194 | — |
| `test_private_library_ownership_and_editor_read_all` | fonction async | 197–217 | — |
| `test_explicit_read_all_permission_without_read_own` | fonction async | 220–234 | — |
| `test_upload_authentication_checked_before_file_processing` | fonction async | 238–270 | — |
| `test_database_failure_removes_only_new_upload_file` | fonction async | 273–295 | — |
| `test_attachments_are_versioned_and_keep_public_caption_until_republication` | fonction async | 298–362 | — |
| `test_attachment_conflicts_versions_and_language_are_atomic` | fonction async | 365–420 | — |
| `test_detach_and_restore_keep_media_history_and_files` | fonction async | 423–455 | — |
| `test_archive_preserves_file_and_blocks_restore_of_archived_media` | fonction async | 458–503 | — |
| `test_live_references_block_archive_even_after_draft_detachment` | fonction async | 506–531 | — |
| `test_media_contributor_cannot_review_own_changes` | fonction async | 534–554 | — |
| `test_database_guards_keep_content_and_history_immutable` | fonction async | 557–575 | — |
| `test_language_specific_captions_and_restoring_a_single_language` | fonction async | 578–638 | — |
| `test_attachment_history_failure_rolls_back_content` | fonction async | 642–694 | — |

### tests/test_media_api.py

[Ouvrir le fichier](../../tests/test_media_api.py) — 321 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `client` | fonction async | 30–49 | — |
| `client.<local>.auth_override` | fonction locale async | 33–35 | — |
| `client.<local>.public_override` | fonction locale async | 37–39 | — |
| `client.<local>.publications_override` | fonction locale async | 41–43 | — |
| `test_http_media_import_preview_attach_publish_and_withdraw` | fonction async | 52–127 | — |
| `test_http_invalid_media_upload_creates_no_file` | fonction async | 131–141 | — |
| `test_http_upload_requires_session_permission_and_rights_metadata` | fonction async | 144–167 | — |
| `test_http_file_limit_and_archive` | fonction async | 170–208 | — |
| `test_shared_image_remains_public_until_last_article_is_withdrawn` | fonction async | 211–247 | — |
| `test_http_placements_validate_language_position_and_alt` | fonction async | 277–284 | — |
| `test_upload_body_limit_before_multipart_parsing` | fonction async | 288–307 | — |
| `test_upload_body_limit_before_multipart_parsing.<local>.inner` | fonction locale async | 291–294 | — |
| `test_upload_body_limit_before_multipart_parsing.<local>.chunks` | fonction locale async | 298–300 | — |
| `test_oversized_request_keeps_cors_headers` | fonction async | 310–321 | — |

### tests/test_model_metadata.py

[Ouvrir le fichier](../../tests/test_model_metadata.py) — 15 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `test_identity_tables_are_registered` | fonction | 5–15 | — |

### tests/test_newsletter.py

[Ouvrir le fichier](../../tests/test_newsletter.py) — 607 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `confirmation_token` | fonction async | 46–60 | — |
| `subscribed` | fonction async | 63–78 | — |
| `content` | fonction | 81–90 | — |
| `queued` | fonction async | 93–99 | — |
| `article` | fonction async | 103–104 | — |
| `test_subscription_consent_confirmation_and_encrypted_unsubscribe_link` | fonction async | 107–146 | — |
| `test_resend_invalidates_old_confirmation_and_expired_or_wrong_links_fail` | fonction async | 149–164 | — |
| `test_existing_active_subscription_is_not_changed_by_another_request` | fonction async | 167–179 | — |
| `test_unsubscribe_is_idempotent_and_resubscribe_requires_new_consent` | fonction async | 182–201 | — |
| `test_unsubscribe_during_new_pending_consent_invalidates_that_confirmation` | fonction async | 204–215 | — |
| `test_address_throttling_preserves_last_valid_link` | fonction async | 218–231 | — |
| `test_campaign_sources_revisions_and_language_filtered_consented_audience` | fonction async | 234–290 | — |
| `test_campaign_rejects_drafts_unpublished_language_and_empty_audience` | fonction async | 293–311 | — |
| `test_campaign_checks_live_article_again_when_queued` | fonction async | 314–329 | — |
| `test_admin_cannot_release_a_campaign_they_created_or_edited` | fonction async | 332–350 | — |
| `test_campaign_operations_require_explicit_staff_permissions` | fonction async | 354–368 | — |
| `test_editor_cannot_release_or_read_subscriber_addresses` | fonction async | 371–396 | — |
| `test_campaign_authorization_rechecks_revocation_and_mfa` | fonction async | 400–421 | — |
| `test_unsubscribe_and_cancel_scrub_unsent_deliveries` | fonction async | 424–456 | — |
| `test_campaign_queue_failure_rolls_back_status_deliveries_and_audit` | fonction async | 459–490 | — |
| `test_confirmation_failure_rolls_back_consent_and_welcome_mail` | fonction async | 493–513 | — |
| `test_postgresql_preserves_consent_campaign_content_and_audit` | fonction async | 533–543 | — |
| `test_downgrade_refuses_to_destroy_newsletter_history` | fonction async | 546–559 | — |
| `test_downgrade_refuses_to_destroy_newsletter_history.<local>.check` | fonction locale | 549–557 | — |
| `test_audience_limit_refuses_partial_campaign_queue` | fonction async | 562–576 | — |
| `test_empty_newsletter_downgrade_and_reupgrade_preserve_catalogue` | fonction async | 579–607 | — |
| `test_empty_newsletter_downgrade_and_reupgrade_preserve_catalogue.<local>.migrate` | fonction locale | 592–597 | — |

### tests/test_newsletter_api.py

[Ouvrir le fichier](../../tests/test_newsletter_api.py) — 214 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `client` | fonction async | 20–29 | — |
| `client.<local>.override` | fonction locale async | 23–25 | — |
| `test_http_double_optin_private_campaign_queue_and_unsubscribe` | fonction async | 32–119 | — |
| `test_http_public_throttle_and_generic_address_requests` | fonction async | 122–131 | — |
| `test_http_requires_explicit_consent_and_valid_language` | fonction async | 146–151 | — |
| `test_http_campaign_validation` | fonction async | 164–177 | — |
| `test_http_invalid_tokens_and_unknown_campaigns_are_safe` | fonction async | 180–191 | — |
| `test_http_campaign_edit_requires_current_version` | fonction async | 194–214 | — |

### tests/test_newsletter_mail.py

[Ouvrir le fichier](../../tests/test_newsletter_mail.py) — 324 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `smtp_settings` | fonction | 25–28 | — |
| `article` | fonction async | 32–33 | — |
| `test_smtp_delivery_uses_persistent_queue_scrubs_payload_and_does_not_repeat` | fonction async | 36–50 | — |
| `test_missing_smtp_leaves_queue_untouched` | fonction async | 53–62 | — |
| `test_smtp_failure_retries_with_backoff_and_stops_after_five_attempts` | fonction async | 65–105 | — |
| `test_smtp_failure_retries_with_backoff_and_stops_after_five_attempts.<local>.failed_delivery` | fonction locale | 74–76 | — |
| `test_expired_confirmation_mail_is_discarded_without_smtp` | fonction async | 108–122 | — |
| `test_expired_lease_can_be_reclaimed_and_live_lease_prevents_another_claim` | fonction async | 125–138 | — |
| `test_obsolete_confirmation_is_never_delivered` | fonction async | 141–153 | — |
| `test_campaign_and_welcome_are_delivered_only_to_confirmed_subscribers` | fonction async | 156–173 | — |
| `test_sender_skips_unsubscribed_cancelled_or_withdrawn_content` | fonction async | 177–226 | — |
| `test_stale_worker_cannot_acknowledge_a_newer_lease` | fonction async | 229–250 | — |
| `test_stale_worker_cannot_acknowledge_a_newer_lease.<local>.after_lease_expiry` | fonction locale async | 238–241 | — |
| `test_unsubscribe_during_inflight_smtp_does_not_reactivate_delivery` | fonction async | 253–266 | — |
| `test_unsubscribe_during_inflight_smtp_does_not_reactivate_delivery.<local>.unsubscribe_inflight` | fonction locale async | 259–261 | — |
| `test_confirmation_payload_has_no_plain_token_columns` | fonction async | 269–276 | — |
| `test_repeated_worker_crashes_exhaust_the_lease_retry_budget` | fonction async | 279–293 | — |
| `test_successful_retry_scrubs_payload_and_keeps_stable_message_id` | fonction async | 296–324 | — |
| `test_successful_retry_scrubs_payload_and_keeps_stable_message_id.<local>.transport` | fonction locale | 304–307 | — |

### tests/test_operations.py

[Ouvrir le fichier](../../tests/test_operations.py) — 698 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `content` | fonction | 41–52 | — |
| `action` | fonction | 55–56 | — |
| `ad` | fonction async | 59–61 | — |
| `active_ad` | fonction async | 64–69 | — |
| `test_ad_destination_rejects_unsafe_urls` | fonction | 81–85 | — |
| `test_ad_content_constraints` | fonction | 98–101 | — |
| `test_ad_lifecycle_versions_and_independent_activation` | fonction async | 104–138 | — |
| `test_any_historical_content_contributor_cannot_activate` | fonction async | 141–157 | — |
| `test_ad_rbac_denies_read_and_write` | fonction async | 161–168 | — |
| `test_revoked_session_cannot_write_ad` | fonction async | 171–182 | — |
| `test_public_ads_schedule_language_placement_priority` | fonction async | 185–199 | — |
| `test_expired_ad_cannot_activate` | fonction async | 202–209 | — |
| `test_ad_images_visibility_and_archive_protection` | fonction async | 212–242 | — |
| `test_missing_or_archived_image_rejected` | fonction async | 245–256 | — |
| `test_article_receipt_count_idempotence_hash_and_timezone` | fonction async | 259–293 | — |
| `test_ad_measurement_impression_before_click_and_duplicates` | fonction async | 296–313 | — |
| `test_receipt_unknown_wrong_language_stale_and_expired` | fonction async | 316–334 | — |
| `test_stopped_ad_receipt_cannot_record` | fonction async | 337–345 | — |
| `test_withdrawn_article_receipt_cannot_record` | fonction async | 348–363 | — |
| `test_statistics_and_audit_permissions` | fonction async | 367–373 | — |
| `test_overview_audit_filters_and_privacy` | fonction async | 376–452 | — |
| `test_postgres_ad_history_and_content_guards` | fonction async | 466–492 | — |
| `test_postgres_analytics_guards` | fonction async | 499–514 | — |
| `test_operations_http_contract_and_no_cache` | fonction async | 517–568 | — |
| `test_operations_http_contract_and_no_cache.<local>.auth_dependency` | fonction locale async | 521–523 | — |
| `test_operations_http_contract_and_no_cache.<local>.public_dependency` | fonction locale async | 525–527 | — |
| `test_scheduled_ad_and_private_history` | fonction async | 571–584 | — |
| `test_ad_permission_does_not_grant_private_media_access` | fonction async | 587–607 | — |
| `test_purge_keeps_counts_and_valid_receipts` | fonction async | 610–624 | — |
| `test_reopen_keeps_live_article_receipt_valid` | fonction async | 627–637 | — |
| `test_reactivated_ad_rejects_previous_receipt` | fonction async | 640–655 | — |
| `test_operations_downgrade_preserves_data` | fonction async | 658–673 | — |
| `test_operations_downgrade_preserves_data.<local>.downgrade` | fonction locale | 664–668 | — |
| `test_receipt_rate_limit_http` | fonction async | 676–698 | — |
| `test_receipt_rate_limit_http.<local>.auth_dependency` | fonction locale async | 680–682 | — |

### tests/test_postgres.py

[Ouvrir le fichier](../../tests/test_postgres.py) — 93 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `connection` | fonction async | 25–35 | — |
| `test_migrated_schema_matches_models` | fonction async | 38–50 | — |
| `test_migrated_schema_matches_models.<local>.check_schema` | fonction locale | 39–48 | — |
| `test_email_uniqueness_is_case_insensitive` | fonction async | 53–58 | — |
| `test_profile_requires_existing_user` | fonction async | 61–66 | — |
| `test_active_role_uniqueness_preserves_history` | fonction async | 69–93 | — |

### tests/test_rbac.py

[Ouvrir le fichier](../../tests/test_rbac.py) — 327 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `connection` | fonction async | 36–46 | — |
| `new_session` | fonction | 49–52 | — |
| `make_user` | fonction async | 55–76 | — |
| `test_catalog_and_explicit_admin_grants` | fonction async | 79–85 | — |
| `test_baseline_roles_cannot_manage_roles` | fonction async | 89–134 | — |
| `test_inactive_admin_denied` | fonction async | 138–141 | — |
| `test_soft_deleted_admin_denied` | fonction async | 144–147 | — |
| `test_missing_user_and_unknown_permission_denied` | fonction async | 150–156 | — |
| `test_union_of_roles_and_priority_grants_no_access` | fonction async | 159–205 | — |
| `test_assign_revoke_and_reassign_preserves_attribution` | fonction async | 208–234 | — |
| `test_role_changes_require_permission` | fonction async | 238–253 | — |
| `test_assignment_rejects_missing_target_or_role` | fonction async | 257–269 | — |
| `test_revoking_missing_assignment_rejected` | fonction async | 272–277 | — |
| `test_failure_after_insert_rolls_back_assignment` | fonction async | 280–300 | — |
| `test_catalog_reapplication_preserves_existing_data` | fonction async | 303–327 | — |
| `test_catalog_reapplication_preserves_existing_data.<local>.repeat_upgrade` | fonction locale | 316–323 | — |

### tests/test_reporting.py

[Ouvrir le fichier](../../tests/test_reporting.py) — 763 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `accepted_proposal` | fonction async | 44–66 | — |
| `draft_report` | fonction async | 69–80 | — |
| `test_report_workflow_preserves_every_content_and_status_revision` | fonction async | 83–158 | — |
| `test_reader_and_editor_cannot_propose_or_write_reports` | fonction async | 161–205 | — |
| `test_ownership_filters_lists_details_and_history` | fonction async | 208–247 | — |
| `test_reporting_requires_verified_mfa` | fonction async | 251–279 | — |
| `test_session_status_and_permissions_rechecked_for_each_operation` | fonction async | 283–322 | — |
| `test_rejected_proposal_can_be_corrected_and_resubmitted` | fonction async | 325–368 | — |
| `test_invalid_decision_rolls_back_status_assignment_and_audit` | fonction async | 382–421 | — |
| `test_version_conflicts_and_duplicate_report_do_not_overwrite_data` | fonction async | 424–464 | — |
| `test_assignment_history_and_access_transfer_to_new_reporter` | fonction async | 467–523 | — |
| `test_submit_requires_source_and_review_changes_requires_reason` | fonction async | 526–564 | — |
| `test_no_self_approval_for_subject_or_report` | fonction async | 567–615 | — |
| `test_audit_and_revisions_are_immutable_in_postgresql` | fonction async | 618–633 | — |
| `test_database_constraints_and_foreign_keys` | fonction async | 636–655 | — |
| `test_failure_after_source_replacement_rolls_back_content_history_and_audit` | fonction async | 658–690 | — |
| `test_migration_refuses_data_loss_and_seeding_preserves_grants` | fonction async | 693–738 | — |
| `test_migration_refuses_data_loss_and_seeding_preserves_grants.<local>.migration_checks` | fonction locale | 717–726 | — |
| `test_pagination_and_status_filters` | fonction async | 741–763 | — |

### tests/test_reporting_api.py

[Ouvrir le fichier](../../tests/test_reporting_api.py) — 195 lignes.

| Symbole | Nature | Lignes | Point d entree HTTP |
|---|---|---|---|
| `client` | fonction async | 15–26 | — |
| `client.<local>.service_override` | fonction locale async | 18–20 | — |
| `test_http_reporting_workflow_and_confidentiality` | fonction async | 29–129 | — |
| `test_http_reporting_denies_anonymous_reader_and_privilege_fields` | fonction async | 132–155 | — |
| `test_http_reporting_validates_pagination_and_filters` | fonction async | 167–176 | — |
| `test_http_reporting_rejects_empty_or_oversized_input` | fonction async | 187–195 | — |
