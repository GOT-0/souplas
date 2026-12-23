from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from souplas.api.errors import install_error_handlers
from souplas.api.media_limits import MediaUploadLimitMiddleware
from souplas.api.router import api_router
from souplas.core.config import get_settings
from souplas.db.session import engine


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    await engine.dispose()


def create_app() -> FastAPI:
    settings = get_settings()
    application = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        debug=settings.app_debug,
        lifespan=lifespan,
    )
    application.add_middleware(
        MediaUploadLimitMiddleware,
        path=f"{settings.api_v1_prefix}/media",
        max_bytes=settings.media_max_bytes,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=[str(origin).rstrip("/") for origin in settings.cors_origins],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.include_router(api_router, prefix=settings.api_v1_prefix)
    install_error_handlers(application)

    @application.middleware("http")
    async def auth_no_cache(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        if request.url.path.startswith(
            (
                f"{settings.api_v1_prefix}/auth",
                f"{settings.api_v1_prefix}/reporting",
                f"{settings.api_v1_prefix}/editorial",
                f"{settings.api_v1_prefix}/publications",
                f"{settings.api_v1_prefix}/media",
                f"{settings.api_v1_prefix}/community",
                f"{settings.api_v1_prefix}/contact",
                f"{settings.api_v1_prefix}/newsletter",
                f"{settings.api_v1_prefix}/advertising",
                f"{settings.api_v1_prefix}/analytics",
                f"{settings.api_v1_prefix}/audit",
            )
        ):
            response.headers["Cache-Control"] = "no-store"
            response.headers["Pragma"] = "no-cache"
        return response

    return application


app = create_app()
