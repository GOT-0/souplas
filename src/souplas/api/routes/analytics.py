import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import AwareDatetime

from souplas.api.dependencies import AnalyticsDomain, AuditDomainService, CurrentPrincipal
from souplas.api.routes.editorial import Limit, Offset
from souplas.schemas.analytics import (
    AdvertisementReceiptInput,
    AdvertisementStatistics,
    ArticleReceiptInput,
    ArticleStatistics,
    AuditDomain,
    AuditResponse,
    OverviewResponse,
    ReceiptResponse,
    RecordEventInput,
    RecordEventResponse,
)
from souplas.schemas.community import Language

router = APIRouter()
audit_router = APIRouter()


async def receipt_limit(request: Request, service: AnalyticsDomain) -> None:
    await service.auth.rate_limit(
        f"analytics-receipt:{request.client.host if request.client else 'unknown'}", 30, 60
    )


async def event_limit(request: Request, service: AnalyticsDomain) -> None:
    await service.auth.rate_limit(
        f"analytics-event:{request.client.host if request.client else 'unknown'}", 120, 60
    )


@router.post("/publications/{identifier}/receipt", response_model=ReceiptResponse, status_code=201)
async def article_receipt(
    identifier: uuid.UUID,
    body: ArticleReceiptInput,
    service: AnalyticsDomain,
    _: Annotated[None, Depends(receipt_limit)],
) -> ReceiptResponse:
    return await service.receipt(identifier, body.language)


@router.post(
    "/advertisements/{identifier}/receipt", response_model=ReceiptResponse, status_code=201
)
async def advertisement_receipt(
    identifier: uuid.UUID,
    body: AdvertisementReceiptInput,
    service: AnalyticsDomain,
    _: Annotated[None, Depends(receipt_limit)],
) -> ReceiptResponse:
    return await service.receipt(identifier, body.language, body.expected_version)


@router.post("/events", response_model=RecordEventResponse)
async def record(
    body: RecordEventInput, service: AnalyticsDomain, _: Annotated[None, Depends(event_limit)]
) -> RecordEventResponse:
    return await service.record(body.token.get_secret_value(), body.event)


@router.get("/overview", response_model=OverviewResponse)
async def overview(service: AnalyticsDomain, principal: CurrentPrincipal) -> OverviewResponse:
    return await service.overview(principal)


@router.get("/publications", response_model=list[ArticleStatistics])
async def article_statistics(
    service: AnalyticsDomain,
    principal: CurrentPrincipal,
    start: date | None = None,
    end: date | None = None,
    language: Language | None = None,
    identifier: uuid.UUID | None = None,
    limit: Limit = 20,
    offset: Offset = 0,
) -> list[ArticleStatistics] | list[AdvertisementStatistics]:
    return await service.daily(principal, False, start, end, language, identifier, limit, offset)


@router.get("/advertisements", response_model=list[AdvertisementStatistics])
async def advertisement_statistics(
    service: AnalyticsDomain,
    principal: CurrentPrincipal,
    start: date | None = None,
    end: date | None = None,
    language: Language | None = None,
    identifier: uuid.UUID | None = None,
    limit: Limit = 20,
    offset: Offset = 0,
) -> list[ArticleStatistics] | list[AdvertisementStatistics]:
    return await service.daily(principal, True, start, end, language, identifier, limit, offset)


@audit_router.get("/events", response_model=list[AuditResponse])
async def audit_events(
    service: AuditDomainService,
    principal: CurrentPrincipal,
    domain: AuditDomain | None = None,
    entity_id: uuid.UUID | None = None,
    actor_id: uuid.UUID | None = None,
    start: AwareDatetime | None = None,
    end: AwareDatetime | None = None,
    limit: Limit = 20,
    offset: Offset = 0,
) -> list[AuditResponse]:
    return await service.events(principal, domain, entity_id, actor_id, start, end, limit, offset)
