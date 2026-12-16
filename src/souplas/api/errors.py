from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from souplas.domains.advertising.errors import AdvertisingError
from souplas.domains.analytics.errors import AnalyticsError
from souplas.domains.auth.errors import AuthError, RateLimited
from souplas.domains.community.errors import CommunityError
from souplas.domains.contact.errors import ContactError
from souplas.domains.editorial.errors import EditorialError
from souplas.domains.identity.rbac import (
    IdentityNotFound,
    PermissionDenied,
    RoleAlreadyAssigned,
    RoleAssignmentNotFound,
)
from souplas.domains.media.errors import MediaError
from souplas.domains.newsletter.errors import NewsletterError
from souplas.domains.reporting.errors import ReportingError


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ContactError)
    async def contact_error(_: Request, exc: ContactError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})

    @app.exception_handler(AdvertisingError)
    @app.exception_handler(AnalyticsError)
    async def operational_error(_: Request, exc: AdvertisingError | AnalyticsError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})

    @app.exception_handler(NewsletterError)
    async def newsletter_error(_: Request, exc: NewsletterError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})

    @app.exception_handler(CommunityError)
    async def community_error(_: Request, exc: CommunityError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})

    @app.exception_handler(MediaError)
    async def media_error(_: Request, exc: MediaError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})

    @app.exception_handler(EditorialError)
    async def editorial_error(_: Request, exc: EditorialError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})

    @app.exception_handler(ReportingError)
    async def reporting_error(_: Request, exc: ReportingError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})

    @app.exception_handler(AuthError)
    async def auth_error(_: Request, exc: AuthError) -> JSONResponse:
        headers = {"Cache-Control": "no-store"}
        if exc.status_code == 401:
            headers["WWW-Authenticate"] = "Bearer"
        if isinstance(exc, RateLimited):
            headers["Retry-After"] = str(exc.retry_after)
        return JSONResponse(
            status_code=exc.status_code, content={"detail": exc.message}, headers=headers
        )

    @app.exception_handler(PermissionDenied)
    async def permission_denied(_: Request, exc: PermissionDenied) -> JSONResponse:
        return JSONResponse(status_code=403, content={"detail": "Permission refusee."})

    @app.exception_handler(IdentityNotFound)
    @app.exception_handler(RoleAssignmentNotFound)
    async def identity_missing(_: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=404, content={"detail": "Identite ou attribution introuvable."}
        )

    @app.exception_handler(RoleAlreadyAssigned)
    async def duplicate_role(_: Request, exc: RoleAlreadyAssigned) -> JSONResponse:
        return JSONResponse(status_code=409, content={"detail": "Ce role est deja attribue."})

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        # The default validation response echoes input, including secrets.
        errors = [{"loc": e["loc"], "msg": e["msg"], "type": e["type"]} for e in exc.errors()]
        return JSONResponse(status_code=422, content={"detail": errors})
