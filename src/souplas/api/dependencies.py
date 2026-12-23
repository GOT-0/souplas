from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from souplas.core.config import get_settings
from souplas.db.session import get_db_session
from souplas.domains.advertising.service import AdvertisingService, PublicAdvertisingService
from souplas.domains.analytics.audit import AuditService
from souplas.domains.analytics.service import AnalyticsService
from souplas.domains.auth.errors import AuthError
from souplas.domains.auth.service import AuthService, Principal
from souplas.domains.community.guest import GuestCommunityService
from souplas.domains.community.likes import PublicationLikeService
from souplas.domains.community.public import PublicCommunityService
from souplas.domains.community.service import CommunityService
from souplas.domains.contact.service import ContactService
from souplas.domains.editorial.homepage import HomepageSelectionService
from souplas.domains.editorial.public import PublicPublicationService
from souplas.domains.editorial.service import EditorialService
from souplas.domains.media.service import MediaService, PublicMediaService
from souplas.domains.newsletter.service import NewsletterService
from souplas.domains.newsletter.subscriptions import SubscriptionService
from souplas.domains.reporting.service import ReportingService

DatabaseSession = Annotated[AsyncSession, Depends(get_db_session)]
bearer = HTTPBearer(auto_error=False)


def get_auth_service(session: DatabaseSession) -> AuthService:
    return AuthService(session, get_settings())


AuthDomain = Annotated[AuthService, Depends(get_auth_service)]


def get_contact_service(auth: AuthDomain) -> ContactService:
    return ContactService(auth)


ContactDomain = Annotated[ContactService, Depends(get_contact_service)]


def get_reporting_service(auth: AuthDomain) -> ReportingService:
    return ReportingService(auth)


ReportingDomain = Annotated[ReportingService, Depends(get_reporting_service)]


def get_editorial_service(auth: AuthDomain) -> EditorialService:
    return EditorialService(auth)


EditorialDomain = Annotated[EditorialService, Depends(get_editorial_service)]


def get_homepage_selection_service(auth: AuthDomain) -> HomepageSelectionService:
    return HomepageSelectionService(auth)


HomepageSelectionDomain = Annotated[
    HomepageSelectionService, Depends(get_homepage_selection_service)
]


def get_public_publications_service(session: DatabaseSession) -> PublicPublicationService:
    return PublicPublicationService(session)


PublicPublicationsDomain = Annotated[
    PublicPublicationService, Depends(get_public_publications_service)
]


async def get_principal(
    service: AuthDomain,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Principal:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthError()
    return await service.authenticate(credentials.credentials)


CurrentPrincipal = Annotated[Principal, Depends(get_principal)]


def get_media_service(auth: AuthDomain) -> MediaService:
    return MediaService(auth)


MediaDomain = Annotated[MediaService, Depends(get_media_service)]


def get_public_media_service(session: DatabaseSession) -> PublicMediaService:
    return PublicMediaService(session, get_settings())


PublicMediaDomain = Annotated[PublicMediaService, Depends(get_public_media_service)]


def get_community_service(auth: AuthDomain) -> CommunityService:
    return CommunityService(auth)


CommunityDomain = Annotated[CommunityService, Depends(get_community_service)]


def get_guest_community_service(auth: AuthDomain) -> GuestCommunityService:
    return GuestCommunityService(auth.session, auth)


GuestCommunityDomain = Annotated[GuestCommunityService, Depends(get_guest_community_service)]


def get_public_community_service(session: DatabaseSession) -> PublicCommunityService:
    return PublicCommunityService(session)


PublicCommunityDomain = Annotated[PublicCommunityService, Depends(get_public_community_service)]


def get_publication_like_service(auth: AuthDomain) -> PublicationLikeService:
    return PublicationLikeService(auth.session, auth)


PublicationLikesDomain = Annotated[PublicationLikeService, Depends(get_publication_like_service)]


def get_newsletter_service(auth: AuthDomain) -> NewsletterService:
    return NewsletterService(auth)


NewsletterDomain = Annotated[NewsletterService, Depends(get_newsletter_service)]


def get_subscription_service(auth: AuthDomain) -> SubscriptionService:
    return SubscriptionService(auth)


SubscriptionDomain = Annotated[SubscriptionService, Depends(get_subscription_service)]


async def rate_limit_request(request: Request, service: AuthDomain) -> None:
    address = request.client.host if request.client else "unknown"
    await service.rate_limit(f"auth-ip:{address}", 30, 60)


async def rate_limit_mfa(service: AuthDomain, principal: CurrentPrincipal) -> None:
    await service.rate_limit(f"mfa:{principal.user_id}", 10, 900)


def get_advertising_service(auth: AuthDomain) -> AdvertisingService:
    return AdvertisingService(auth)


AdvertisingDomain = Annotated[AdvertisingService, Depends(get_advertising_service)]


def get_public_advertising_service(
    session: DatabaseSession, auth: AuthDomain
) -> PublicAdvertisingService:
    return PublicAdvertisingService(session, auth)


PublicAdvertisingDomain = Annotated[
    PublicAdvertisingService, Depends(get_public_advertising_service)
]


def get_analytics_service(auth: AuthDomain) -> AnalyticsService:
    return AnalyticsService(auth)


AnalyticsDomain = Annotated[AnalyticsService, Depends(get_analytics_service)]


def get_audit_service(auth: AuthDomain) -> AuditService:
    return AuditService(auth)


AuditDomainService = Annotated[AuditService, Depends(get_audit_service)]
