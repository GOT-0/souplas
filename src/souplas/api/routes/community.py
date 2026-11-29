import uuid

from fastapi import APIRouter, Header, Request

from souplas.api.dependencies import (
    CommunityDomain,
    CurrentPrincipal,
    GuestCommunityDomain,
    PublicationLikesDomain,
    PublicCommunityDomain,
)
from souplas.api.routes.editorial import Limit, Offset
from souplas.schemas.community import (
    CommentCreate,
    CommentDelete,
    CommentModeration,
    CommentResponse,
    CommentStatus,
    CommentUpdate,
    CommunityEventResponse,
    GuestCommentCreate,
    Language,
    PublicationLikeCount,
    PublicationLikeState,
    PublicComment,
    ReportCreate,
    ReportResolve,
    ReportResponse,
    ReportStatus,
)

router = APIRouter()


@router.post(
    "/guest/publications/{publication_id}/comments", response_model=CommentResponse, status_code=201
)
async def guest_create_comment(
    publication_id: uuid.UUID,
    body: GuestCommentCreate,
    service: GuestCommunityDomain,
    request: Request,
    x_guest_token: str = Header(),
) -> CommentResponse:
    return await service.create(
        publication_id, body, x_guest_token, request.client.host if request.client else "unknown"
    )


@router.post("/guest/comments/{comment_id}/reports", response_model=ReportResponse, status_code=201)
async def guest_report_comment(
    comment_id: uuid.UUID,
    body: ReportCreate,
    service: GuestCommunityDomain,
    request: Request,
    x_guest_token: str = Header(),
) -> ReportResponse:
    return await service.report(
        comment_id, body, x_guest_token, request.client.host if request.client else "unknown"
    )


@router.get("/guest/publications/{publication_id}/likes/me", response_model=PublicationLikeState)
async def guest_like_state(
    publication_id: uuid.UUID,
    service: GuestCommunityDomain,
    x_guest_token: str = Header(),
    language: Language = "fr",
) -> PublicationLikeState:
    return PublicationLikeState(liked=await service.liked(publication_id, language, x_guest_token))


@router.put("/guest/publications/{publication_id}/likes/me", response_model=PublicationLikeState)
async def guest_like(
    publication_id: uuid.UUID,
    service: GuestCommunityDomain,
    request: Request,
    x_guest_token: str = Header(),
    language: Language = "fr",
) -> PublicationLikeState:
    return PublicationLikeState(
        liked=await service.set_like(
            publication_id,
            language,
            x_guest_token,
            request.client.host if request.client else "unknown",
            True,
        )
    )


@router.delete("/guest/publications/{publication_id}/likes/me", response_model=PublicationLikeState)
async def guest_unlike(
    publication_id: uuid.UUID,
    service: GuestCommunityDomain,
    request: Request,
    x_guest_token: str = Header(),
    language: Language = "fr",
) -> PublicationLikeState:
    return PublicationLikeState(
        liked=await service.set_like(
            publication_id,
            language,
            x_guest_token,
            request.client.host if request.client else "unknown",
            False,
        )
    )


@router.get("/publications/{publication_id}/likes", response_model=PublicationLikeCount)
async def publication_likes(
    publication_id: uuid.UUID, service: PublicationLikesDomain, language: Language = "fr"
) -> PublicationLikeCount:
    return PublicationLikeCount(count=await service.count(publication_id, language))


@router.get("/publications/{publication_id}/likes/me", response_model=PublicationLikeState)
async def own_publication_like(
    publication_id: uuid.UUID,
    service: PublicationLikesDomain,
    principal: CurrentPrincipal,
    language: Language = "fr",
) -> PublicationLikeState:
    return PublicationLikeState(liked=await service.own(principal, publication_id, language))


@router.put("/publications/{publication_id}/likes/me", response_model=PublicationLikeState)
async def like_publication(
    publication_id: uuid.UUID,
    service: PublicationLikesDomain,
    principal: CurrentPrincipal,
    language: Language = "fr",
) -> PublicationLikeState:
    return PublicationLikeState(
        liked=await service.set_like(principal, publication_id, language, True)
    )


@router.delete("/publications/{publication_id}/likes/me", response_model=PublicationLikeState)
async def unlike_publication(
    publication_id: uuid.UUID,
    service: PublicationLikesDomain,
    principal: CurrentPrincipal,
    language: Language = "fr",
) -> PublicationLikeState:
    return PublicationLikeState(
        liked=await service.set_like(principal, publication_id, language, False)
    )


@router.get("/publications/{publication_id}/comments", response_model=list[PublicComment])
async def public_comments(
    publication_id: uuid.UUID,
    service: PublicCommunityDomain,
    language: Language = "fr",
    parent_id: uuid.UUID | None = None,
    limit: Limit = 20,
    offset: Offset = 0,
) -> list[PublicComment]:
    return await service.list_comments(publication_id, language, parent_id, limit, offset)


@router.post(
    "/publications/{publication_id}/comments", response_model=CommentResponse, status_code=201
)
async def create_comment(
    publication_id: uuid.UUID,
    body: CommentCreate,
    service: CommunityDomain,
    principal: CurrentPrincipal,
) -> CommentResponse:
    return await service.create(principal, publication_id, body)


@router.get("/comments/me", response_model=list[CommentResponse])
async def own_comments(
    service: CommunityDomain,
    principal: CurrentPrincipal,
    status: CommentStatus | None = None,
    limit: Limit = 20,
    offset: Offset = 0,
) -> list[CommentResponse]:
    return await service.own_comments(principal, status, limit, offset)


@router.get("/comments/me/{comment_id}", response_model=CommentResponse)
async def own_comment(
    comment_id: uuid.UUID, service: CommunityDomain, principal: CurrentPrincipal
) -> CommentResponse:
    return await service.get_own(principal, comment_id)


@router.get("/comments/{comment_id}", response_model=PublicComment)
async def public_comment(comment_id: uuid.UUID, service: PublicCommunityDomain) -> PublicComment:
    return await service.get(comment_id)


@router.put("/comments/{comment_id}", response_model=CommentResponse)
async def edit_comment(
    comment_id: uuid.UUID,
    body: CommentUpdate,
    service: CommunityDomain,
    principal: CurrentPrincipal,
) -> CommentResponse:
    return await service.update(principal, comment_id, body)


@router.delete("/comments/{comment_id}", response_model=CommentResponse)
async def delete_comment(
    comment_id: uuid.UUID,
    body: CommentDelete,
    service: CommunityDomain,
    principal: CurrentPrincipal,
) -> CommentResponse:
    return await service.delete(principal, comment_id, body)


@router.post("/comments/{comment_id}/reports", response_model=ReportResponse, status_code=201)
async def report_comment(
    comment_id: uuid.UUID, body: ReportCreate, service: CommunityDomain, principal: CurrentPrincipal
) -> ReportResponse:
    return await service.report(principal, comment_id, body)


@router.get("/reports/me", response_model=list[ReportResponse])
async def own_reports(
    service: CommunityDomain,
    principal: CurrentPrincipal,
    status: ReportStatus | None = None,
    limit: Limit = 20,
    offset: Offset = 0,
) -> list[ReportResponse]:
    return await service.reports(principal, True, status, limit, offset)


@router.get("/moderation/comments", response_model=list[CommentResponse])
async def comment_queue(
    service: CommunityDomain,
    principal: CurrentPrincipal,
    status: CommentStatus | None = "pending",
    publication_id: uuid.UUID | None = None,
    language: Language | None = None,
    limit: Limit = 20,
    offset: Offset = 0,
) -> list[CommentResponse]:
    return await service.moderation_comments(
        principal, status, publication_id, language, limit, offset
    )


@router.post("/moderation/comments/{comment_id}", response_model=CommentResponse)
async def moderate_comment(
    comment_id: uuid.UUID,
    body: CommentModeration,
    service: CommunityDomain,
    principal: CurrentPrincipal,
) -> CommentResponse:
    return await service.moderate(principal, comment_id, body)


@router.get("/moderation/comments/{comment_id}/events", response_model=list[CommunityEventResponse])
async def comment_events(
    comment_id: uuid.UUID,
    service: CommunityDomain,
    principal: CurrentPrincipal,
    limit: Limit = 20,
    offset: Offset = 0,
) -> list[CommunityEventResponse]:
    return await service.comment_events(principal, comment_id, limit, offset)


@router.get("/moderation/reports", response_model=list[ReportResponse])
async def report_queue(
    service: CommunityDomain,
    principal: CurrentPrincipal,
    status: ReportStatus | None = "open",
    limit: Limit = 20,
    offset: Offset = 0,
) -> list[ReportResponse]:
    return await service.reports(principal, False, status, limit, offset)


@router.post("/moderation/reports/{report_id}/resolve", response_model=ReportResponse)
async def resolve_report(
    report_id: uuid.UUID, body: ReportResolve, service: CommunityDomain, principal: CurrentPrincipal
) -> ReportResponse:
    return await service.resolve(principal, report_id, body)


@router.get("/moderation/reports/{report_id}/events", response_model=list[CommunityEventResponse])
async def report_events(
    report_id: uuid.UUID,
    service: CommunityDomain,
    principal: CurrentPrincipal,
    limit: Limit = 20,
    offset: Offset = 0,
) -> list[CommunityEventResponse]:
    return await service.report_events(principal, report_id, limit, offset)
