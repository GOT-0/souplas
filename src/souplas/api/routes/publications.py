from fastapi import APIRouter

from souplas.api.dependencies import PublicPublicationsDomain
from souplas.api.routes.editorial import Limit, Offset
from souplas.schemas.editorial import Language, PublicPublicationResponse, PublicPublicationSummary

router = APIRouter()


@router.get("", response_model=list[PublicPublicationSummary])
async def publications(
    service: PublicPublicationsDomain,
    language: Language = "fr",
    limit: Limit = 20,
    offset: Offset = 0,
) -> list[PublicPublicationSummary]:
    return await service.list_publications(language, limit, offset)


@router.get("/{language}/{slug}", response_model=PublicPublicationResponse)
async def publication(
    language: Language, slug: str, service: PublicPublicationsDomain
) -> PublicPublicationResponse:
    return await service.get(language, slug)
