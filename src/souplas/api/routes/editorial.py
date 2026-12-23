import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Path, Query, Response

from souplas.api.dependencies import CurrentPrincipal, EditorialDomain, HomepageSelectionDomain
from souplas.api.media_response import image_response
from souplas.schemas.editorial import (
    AssignedTranslationResponse,
    DirectPublish,
    EditorialNotification,
    EditorialRubric,
    EventResponse,
    GeographicScope,
    HomepageSelectionResponse,
    HomepageSelectionUpdate,
    Language,
    PublicationAction,
    PublicationCreate,
    PublicationPublish,
    PublicationReleasePlan,
    PublicationResponse,
    PublicationRestore,
    PublicationReview,
    PublicationStatus,
    PublicationSummary,
    ReleaseSelection,
    RevisionResponse,
    SignatureUpdate,
    TaxonomyUpdate,
    TranslationAssignment,
    TranslationCreate,
    TranslationPublish,
    TranslationResponse,
    TranslationReview,
    TranslationUpdate,
    VersionInput,
    WithdrawalCreate,
    WithdrawalDecision,
    WithdrawalListItem,
    WithdrawalResponse,
)
from souplas.schemas.media import MediaAttach, MediaPlacement

router = APIRouter()
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]
RevisionVersion = Annotated[int, Path(ge=1)]


@router.get("/notifications", response_model=list[EditorialNotification])
async def notifications(
    service: EditorialDomain,
    principal: CurrentPrincipal,
) -> list[EditorialNotification]:
    return await service.notifications(principal)


@router.get("/homepage-selection", response_model=HomepageSelectionResponse)
async def homepage_selection(
    service: HomepageSelectionDomain, principal: CurrentPrincipal
) -> HomepageSelectionResponse:
    return await service.read(principal)


@router.put("/homepage-selection", response_model=HomepageSelectionResponse)
async def update_homepage_selection(
    body: HomepageSelectionUpdate, service: HomepageSelectionDomain, principal: CurrentPrincipal
) -> HomepageSelectionResponse:
    return await service.update(principal, body)


@router.get("/withdrawal-requests", response_model=list[WithdrawalListItem])
async def withdrawal_requests(
    service: EditorialDomain,
    principal: CurrentPrincipal,
    publication_id: uuid.UUID | None = None,
    status: Literal["pending", "accepted", "refused"] | None = None,
    limit: Limit = 20,
    offset: Offset = 0,
) -> list[WithdrawalListItem]:
    return await service.withdrawals(principal, publication_id, status, limit, offset)


@router.post(
    "/publications/{publication_id}/withdrawal-requests",
    response_model=WithdrawalResponse,
    status_code=201,
)
async def request_withdrawal(
    publication_id: uuid.UUID,
    body: WithdrawalCreate,
    service: EditorialDomain,
    principal: CurrentPrincipal,
) -> WithdrawalResponse:
    return await service.request_withdrawal(principal, publication_id, body)


@router.post(
    "/publications/{publication_id}/withdrawal-requests/{request_id}/decision",
    response_model=WithdrawalResponse,
)
async def decide_withdrawal(
    publication_id: uuid.UUID,
    request_id: uuid.UUID,
    body: WithdrawalDecision,
    service: EditorialDomain,
    principal: CurrentPrincipal,
) -> WithdrawalResponse:
    return await service.decide_withdrawal(principal, publication_id, request_id, body)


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
    mine: bool = False,
    live: bool | None = None,
    limit: Limit = 20,
    offset: Offset = 0,
) -> list[PublicationSummary]:
    return await service.list_publications(
        principal,
        language,
        source_report_id,
        limit,
        offset,
        status,
        geographic_scope,
        category,
        department_code,
        country_code,
        geography_needs_review,
        mine,
        live,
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


@router.get("/assigned-translations", response_model=list[AssignedTranslationResponse])
async def assigned_translations(
    service: EditorialDomain,
    principal: CurrentPrincipal,
) -> list[AssignedTranslationResponse]:
    return await service.assigned_translations(principal)


@router.get(
    "/assigned-translations/{publication_id}/{language}",
    response_model=AssignedTranslationResponse,
)
async def assigned_translation(
    publication_id: uuid.UUID,
    language: Language,
    service: EditorialDomain,
    principal: CurrentPrincipal,
) -> AssignedTranslationResponse:
    return await service.assigned_translation(principal, publication_id, language)


@router.put(
    "/assigned-translations/{publication_id}/{language}",
    response_model=AssignedTranslationResponse,
)
async def update_assigned_translation(
    publication_id: uuid.UUID,
    language: Language,
    body: TranslationUpdate,
    service: EditorialDomain,
    principal: CurrentPrincipal,
) -> AssignedTranslationResponse:
    return await service.update_assigned_translation(principal, publication_id, language, body)


@router.post(
    "/assigned-translations/{publication_id}/{language}/submit",
    response_model=AssignedTranslationResponse,
)
async def submit_assigned_translation(
    publication_id: uuid.UUID,
    language: Language,
    body: VersionInput,
    service: EditorialDomain,
    principal: CurrentPrincipal,
) -> AssignedTranslationResponse:
    return await service.submit_translation(
        principal, publication_id, language, body.expected_version
    )


@router.post(
    "/publications/{publication_id}/translations/{language}/assign",
    response_model=PublicationResponse,
)
async def assign_translation(
    publication_id: uuid.UUID,
    language: Language,
    body: TranslationAssignment,
    service: EditorialDomain,
    principal: CurrentPrincipal,
) -> PublicationResponse:
    return await service.assign_translation(principal, publication_id, language, body)


@router.post(
    "/publications/{publication_id}/translations/{language}/review",
    response_model=PublicationResponse,
)
async def review_translation(
    publication_id: uuid.UUID,
    language: Language,
    body: TranslationReview,
    service: EditorialDomain,
    principal: CurrentPrincipal,
) -> PublicationResponse:
    return await service.review_translation(principal, publication_id, language, body)


@router.post(
    "/publications/{publication_id}/translations/{language}/publish",
    response_model=PublicationResponse,
)
async def publish_translation(
    publication_id: uuid.UUID,
    language: Language,
    body: TranslationPublish,
    service: EditorialDomain,
    principal: CurrentPrincipal,
) -> PublicationResponse:
    return await service.release(
        principal,
        publication_id,
        PublicationPublish(
            expected_version=body.expected_version,
            confirm_publication=body.confirm_publication,
            selections=[
                ReleaseSelection(language=language, approved_version=body.approved_version)
            ],
        ),
    )


@router.post(
    "/publications/{publication_id}/translations/{language}/withdraw",
    response_model=PublicationResponse,
)
async def withdraw_translation(
    publication_id: uuid.UUID,
    language: Language,
    body: PublicationAction,
    service: EditorialDomain,
    principal: CurrentPrincipal,
) -> PublicationResponse:
    return await service.withdraw_translation(principal, publication_id, language, body)


@router.post(
    "/publications/{publication_id}/translations/{language}/reopen",
    response_model=PublicationResponse,
)
async def reopen_translation(
    publication_id: uuid.UUID,
    language: Language,
    body: PublicationAction,
    service: EditorialDomain,
    principal: CurrentPrincipal,
) -> PublicationResponse:
    return await service.reopen_translation(principal, publication_id, language, body)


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
    body: PublicationPublish,
    service: EditorialDomain,
    principal: CurrentPrincipal,
) -> PublicationResponse:
    return await service.release(principal, publication_id, body)


@router.get("/publications/{publication_id}/release-plan", response_model=PublicationReleasePlan)
async def release_plan(
    publication_id: uuid.UUID,
    service: EditorialDomain,
    principal: CurrentPrincipal,
) -> PublicationReleasePlan:
    return await service.release_plan(principal, publication_id)


@router.post("/publications/{publication_id}/direct-publish", response_model=PublicationResponse)
async def direct_publish(
    publication_id: uuid.UUID,
    body: DirectPublish,
    service: EditorialDomain,
    principal: CurrentPrincipal,
) -> PublicationResponse:
    return await service.direct_publish(principal, publication_id, body)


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


@router.put("/publications/{publication_id}/signature", response_model=PublicationResponse)
async def update_signature(
    publication_id: uuid.UUID,
    body: SignatureUpdate,
    service: EditorialDomain,
    principal: CurrentPrincipal,
) -> PublicationResponse:
    return await service.update_signature(principal, publication_id, body)


@router.get(
    "/assigned-translations/{publication_id}/{language}/media/{media_id}", response_class=Response
)
async def assigned_media(
    publication_id: uuid.UUID,
    language: Language,
    media_id: uuid.UUID,
    service: EditorialDomain,
    principal: CurrentPrincipal,
) -> Response:
    data, content_type = await service.assigned_media_content(
        principal, publication_id, language, media_id
    )
    return image_response(data, content_type)
