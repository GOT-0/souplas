import uuid
from typing import Annotated

from fastapi import APIRouter, Path, Query

from souplas.api.dependencies import CurrentPrincipal, EditorialDomain
from souplas.schemas.editorial import (
    EditorialRubric,
    EventResponse,
    GeographicScope,
    Language,
    PublicationAction,
    PublicationCreate,
    PublicationResponse,
    PublicationRestore,
    PublicationReview,
    PublicationStatus,
    PublicationSummary,
    RevisionResponse,
    TaxonomyUpdate,
    TranslationCreate,
    TranslationResponse,
    TranslationUpdate,
    VersionInput,
)
from souplas.schemas.media import MediaAttach, MediaPlacement

router = APIRouter()
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]
RevisionVersion = Annotated[int, Path(ge=1)]


@router.get("/publications", response_model=list[PublicationSummary])
async def publications(
    service: EditorialDomain,
    principal: CurrentPrincipal,
    language: Language | None = None,
    source_report_id: uuid.UUID | None = None,
    status: PublicationStatus | None = None,
    geographic_scope: GeographicScope | None = None,
    category: EditorialRubric | None = None,
    department_code: str | None = Query(
        default=None, pattern=r"^HT-(AR|CE|GA|NI|ND|NE|NO|OU|SD|SE)$"
    ),
    country_code: str | None = Query(default=None, pattern=r"^[A-Z]{2}$"),
    geography_needs_review: bool | None = None,
    limit: Limit = 20,
    offset: Offset = 0,
) -> list[PublicationSummary]:
    return await service.list_publications(
        principal, language, source_report_id, limit, offset, status,
        geographic_scope, category, department_code, country_code,
        geography_needs_review,
    )


@router.post("/publications", response_model=PublicationResponse, status_code=201)
async def create_publication(
    body: PublicationCreate,
    service: EditorialDomain,
    principal: CurrentPrincipal,
) -> PublicationResponse:
    return await service.create(principal, body)


@router.get("/publications/{publication_id}", response_model=PublicationResponse)
async def publication(
    publication_id: uuid.UUID,
    service: EditorialDomain,
    principal: CurrentPrincipal,
) -> PublicationResponse:
    return await service.get(principal, publication_id)


@router.put("/publications/{publication_id}/taxonomy", response_model=PublicationResponse)
async def update_taxonomy(
    publication_id: uuid.UUID,
    body: TaxonomyUpdate,
    service: EditorialDomain,
    principal: CurrentPrincipal,
) -> PublicationResponse:
    return await service.update_taxonomy(principal, publication_id, body)


@router.post(
    "/publications/{publication_id}/translations",
    response_model=PublicationResponse,
    status_code=201,
)
async def add_translation(
    publication_id: uuid.UUID,
    body: TranslationCreate,
    service: EditorialDomain,
    principal: CurrentPrincipal,
) -> PublicationResponse:
    return await service.add_translation(principal, publication_id, body)


@router.get(
    "/publications/{publication_id}/translations/{language}", response_model=TranslationResponse
)
async def translation(
    publication_id: uuid.UUID,
    language: Language,
    service: EditorialDomain,
    principal: CurrentPrincipal,
) -> TranslationResponse:
    return await service.translation(principal, publication_id, language)


@router.put(
    "/publications/{publication_id}/translations/{language}", response_model=PublicationResponse
)
async def update_translation(
    publication_id: uuid.UUID,
    language: Language,
    body: TranslationUpdate,
    service: EditorialDomain,
    principal: CurrentPrincipal,
) -> PublicationResponse:
    return await service.update_translation(principal, publication_id, language, body)


@router.get("/publications/{publication_id}/revisions", response_model=list[RevisionResponse])
async def revisions(
    publication_id: uuid.UUID,
    service: EditorialDomain,
    principal: CurrentPrincipal,
    limit: Limit = 20,
    offset: Offset = 0,
) -> list[RevisionResponse]:
    return await service.revisions(principal, publication_id, limit, offset)


@router.get("/publications/{publication_id}/revisions/{version}", response_model=RevisionResponse)
async def revision(
    publication_id: uuid.UUID,
    version: RevisionVersion,
    service: EditorialDomain,
    principal: CurrentPrincipal,
) -> RevisionResponse:
    return await service.revision(principal, publication_id, version)


@router.get("/publications/{publication_id}/events", response_model=list[EventResponse])
async def events(
    publication_id: uuid.UUID,
    service: EditorialDomain,
    principal: CurrentPrincipal,
    limit: Limit = 20,
    offset: Offset = 0,
) -> list[EventResponse]:
    return await service.events(principal, publication_id, limit, offset)


@router.post("/publications/{publication_id}/restore", response_model=PublicationResponse)
async def restore(
    publication_id: uuid.UUID,
    body: PublicationRestore,
    service: EditorialDomain,
    principal: CurrentPrincipal,
) -> PublicationResponse:
    return await service.restore(principal, publication_id, body)


@router.post("/publications/{publication_id}/submit", response_model=PublicationResponse)
async def submit(
    publication_id: uuid.UUID,
    body: VersionInput,
    service: EditorialDomain,
    principal: CurrentPrincipal,
) -> PublicationResponse:
    return await service.submit(principal, publication_id, body.expected_version)


@router.post("/publications/{publication_id}/review", response_model=PublicationResponse)
async def review(
    publication_id: uuid.UUID,
    body: PublicationReview,
    service: EditorialDomain,
    principal: CurrentPrincipal,
) -> PublicationResponse:
    return await service.review(principal, publication_id, body)


@router.post("/publications/{publication_id}/publish", response_model=PublicationResponse)
async def publish(
    publication_id: uuid.UUID,
    body: VersionInput,
    service: EditorialDomain,
    principal: CurrentPrincipal,
) -> PublicationResponse:
    return await service.publish(principal, publication_id, body.expected_version)


@router.post("/publications/{publication_id}/reopen", response_model=PublicationResponse)
async def reopen(
    publication_id: uuid.UUID,
    body: PublicationAction,
    service: EditorialDomain,
    principal: CurrentPrincipal,
) -> PublicationResponse:
    return await service.reopen(principal, publication_id, body)


@router.post("/publications/{publication_id}/withdraw", response_model=PublicationResponse)
async def withdraw(
    publication_id: uuid.UUID,
    body: PublicationAction,
    service: EditorialDomain,
    principal: CurrentPrincipal,
) -> PublicationResponse:
    return await service.withdraw(principal, publication_id, body)


@router.post(
    "/publications/{publication_id}/media", response_model=PublicationResponse, status_code=201
)
async def attach_media(
    publication_id: uuid.UUID,
    body: MediaAttach,
    service: EditorialDomain,
    principal: CurrentPrincipal,
) -> PublicationResponse:
    return await service.attach_media(principal, publication_id, body)


@router.put(
    "/publications/{publication_id}/media/{language}/{media_id}", response_model=PublicationResponse
)
async def update_media(
    publication_id: uuid.UUID,
    language: Language,
    media_id: uuid.UUID,
    body: MediaPlacement,
    service: EditorialDomain,
    principal: CurrentPrincipal,
) -> PublicationResponse:
    return await service.update_media(principal, publication_id, language, media_id, body)


@router.delete(
    "/publications/{publication_id}/media/{language}/{media_id}", response_model=PublicationResponse
)
async def detach_media(
    publication_id: uuid.UUID,
    language: Language,
    media_id: uuid.UUID,
    body: PublicationAction,
    service: EditorialDomain,
    principal: CurrentPrincipal,
) -> PublicationResponse:
    return await service.detach_media(principal, publication_id, language, media_id, body)
