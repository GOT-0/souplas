from fastapi import APIRouter

from souplas.api.routes import (
    advertising,
    analytics,
    auth,
    community,
    contact,
    editorial,
    health,
    identity,
    media,
    newsletter,
    publications,
    reporting,
)

api_router = APIRouter()
api_router.include_router(health.router, prefix="/health", tags=["health"])
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(auth.avatar_router, prefix="/auth", tags=["auth"])
api_router.include_router(identity.router, prefix="/identity", tags=["identity"])
api_router.include_router(reporting.router, prefix="/reporting", tags=["reporting"])
api_router.include_router(editorial.router, prefix="/editorial", tags=["editorial"])
api_router.include_router(contact.router, prefix="/contact", tags=["contact"])
api_router.include_router(contact.editorial_router, prefix="/editorial/contacts", tags=["contact"])
api_router.include_router(publications.router, prefix="/publications", tags=["publications"])
api_router.include_router(media.router, prefix="/media", tags=["media"])
api_router.include_router(community.router, prefix="/community", tags=["community"])
api_router.include_router(newsletter.router, prefix="/newsletter", tags=["newsletter"])

api_router.include_router(advertising.router, prefix="/advertising", tags=["advertising"])
api_router.include_router(analytics.router, prefix="/analytics", tags=["analytics"])
api_router.include_router(analytics.audit_router, prefix="/audit", tags=["audit"])
