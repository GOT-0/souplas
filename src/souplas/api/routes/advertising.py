import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from souplas.api.dependencies import AdvertisingDomain, CurrentPrincipal, PublicAdvertisingDomain
from souplas.api.routes.editorial import Limit, Offset
from souplas.schemas.advertising import (
    AdvertisementAction,
    AdvertisementContent,
    AdvertisementEventResponse,
    AdvertisementResponse,
    AdvertisementUpdate,
    Placement,
    PublicAdvertisement,
)
from souplas.schemas.community import Language

router = APIRouter()


@router.get("/campaigns/{identifier}/events", response_model=list[AdvertisementEventResponse])
async def campaign_events(
    identifier: uuid.UUID,
    service: AdvertisingDomain,
    principal: CurrentPrincipal,
    limit: Limit = 20,
    offset: Offset = 0,
) -> list[AdvertisementEventResponse]:
    return await service.events(principal, identifier, limit, offset)


@router.get("/placements/{placement}", response_model=list[PublicAdvertisement])
async def placements(
    placement: Placement,
    service: PublicAdvertisingDomain,
    language: Language = "fr",
    limit: Annotated[int, Query(ge=1, le=10)] = 3,
) -> list[PublicAdvertisement]:
    return await service.placements(placement, language, limit)


@router.post("/campaigns", response_model=AdvertisementResponse, status_code=201)
async def create(
    body: AdvertisementContent, service: AdvertisingDomain, principal: CurrentPrincipal
) -> AdvertisementResponse:
    return await service.create(principal, body)


@router.get("/campaigns", response_model=list[AdvertisementResponse])
async def campaigns(
    service: AdvertisingDomain, principal: CurrentPrincipal, limit: Limit = 20, offset: Offset = 0
) -> list[AdvertisementResponse]:
    return await service.list_campaigns(principal, limit, offset)


@router.get("/campaigns/{identifier}", response_model=AdvertisementResponse)
async def campaign(
    identifier: uuid.UUID, service: AdvertisingDomain, principal: CurrentPrincipal
) -> AdvertisementResponse:
    return await service.get(principal, identifier)


@router.put("/campaigns/{identifier}", response_model=AdvertisementResponse)
async def update(
    identifier: uuid.UUID,
    body: AdvertisementUpdate,
    service: AdvertisingDomain,
    principal: CurrentPrincipal,
) -> AdvertisementResponse:
    return await service.update(principal, identifier, body)


@router.post("/campaigns/{identifier}/activate", response_model=AdvertisementResponse)
async def activate(
    identifier: uuid.UUID,
    body: AdvertisementAction,
    service: AdvertisingDomain,
    principal: CurrentPrincipal,
) -> AdvertisementResponse:
    return await service.transition(principal, identifier, "activate", body)


@router.post("/campaigns/{identifier}/pause", response_model=AdvertisementResponse)
async def pause(
    identifier: uuid.UUID,
    body: AdvertisementAction,
    service: AdvertisingDomain,
    principal: CurrentPrincipal,
) -> AdvertisementResponse:
    return await service.transition(principal, identifier, "pause", body)


@router.post("/campaigns/{identifier}/archive", response_model=AdvertisementResponse)
async def archive(
    identifier: uuid.UUID,
    body: AdvertisementAction,
    service: AdvertisingDomain,
    principal: CurrentPrincipal,
) -> AdvertisementResponse:
    return await service.transition(principal, identifier, "archive", body)
