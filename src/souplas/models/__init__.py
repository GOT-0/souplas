from sqlalchemy import Index

from souplas.models.advertising import Advertisement, AdvertisementEvent
from souplas.models.analytics import AnalyticsCoverage, AnalyticsDailyCount, AnalyticsReceipt
from souplas.models.auth import (
    AuthActionToken,
    AuthEvent,
    AuthMail,
    AuthMFA,
    AuthSession,
    AuthThrottle,
    MFARecoveryCode,
)
from souplas.models.community import (
    Comment,
    CommentEvent,
    CommentReport,
    PublicationLike,
    ReportEvent,
)
from souplas.models.contact import ContactEvent, ContactMessage
from souplas.models.editorial import (
    Country,
    HaitiDepartment,
    HomepageSelection,
    HomepageSelectionEvent,
    LiveTranslation,
    Publication,
    PublicationEvent,
    PublicationRevision,
    PublicationTranslation,
    TranslationWorkflow,
)
from souplas.models.identity import Permission, Role, RolePermission, User, UserProfile, UserRole
from souplas.models.media import LiveMedia, MediaAsset, MediaEvent, PublicationMedia
from souplas.models.newsletter import (
    NewsletterArticle,
    NewsletterCampaign,
    NewsletterCampaignEvent,
    NewsletterConfirmation,
    NewsletterDelivery,
    NewsletterSubscriber,
    NewsletterSubscriberEvent,
)
from souplas.models.reporting import (
    Proposal,
    Report,
    ReportingAssignment,
    ReportingEvent,
    ReportRevision,
    ReportSource,
)

__all__ = [
    "ContactMessage",
    "ContactEvent",
    "Advertisement",
    "AdvertisementEvent",
    "AnalyticsDailyCount",
    "AnalyticsReceipt",
    "AnalyticsCoverage",
    "NewsletterArticle",
    "NewsletterCampaign",
    "NewsletterCampaignEvent",
    "NewsletterConfirmation",
    "NewsletterDelivery",
    "NewsletterSubscriber",
    "NewsletterSubscriberEvent",
    "Comment",
    "Country",
    "CommentEvent",
    "CommentReport",
    "PublicationLike",
    "ReportEvent",
    "MediaAsset",
    "MediaEvent",
    "PublicationMedia",
    "LiveMedia",
    "AuthActionToken",
    "AuthEvent",
    "AuthMail",
    "AuthMFA",
    "AuthSession",
    "AuthThrottle",
    "MFARecoveryCode",
    "LiveTranslation",
    "HomepageSelection",
    "HomepageSelectionEvent",
    "HaitiDepartment",
    "Permission",
    "Proposal",
    "Publication",
    "PublicationEvent",
    "PublicationRevision",
    "PublicationTranslation",
    "TranslationWorkflow",
    "Report",
    "ReportingAssignment",
    "ReportingEvent",
    "ReportRevision",
    "ReportSource",
    "Role",
    "RolePermission",
    "User",
    "UserProfile",
    "UserRole",
]

# Global audit browsing uses a time index on each historical source.

for _event in (
    ContactEvent,
    AuthEvent,
    ReportingEvent,
    PublicationEvent,
    MediaEvent,
    CommentEvent,
    ReportEvent,
    NewsletterCampaignEvent,
    NewsletterSubscriberEvent,
    AdvertisementEvent,
):
    Index(f"ix_{_event.__tablename__}_audit_time", _event.occurred_at, _event.id)
Index("ix_user_roles_audit_assigned", UserRole.assigned_at, UserRole.id)
Index("ix_user_roles_audit_revoked", UserRole.revoked_at, UserRole.id)
