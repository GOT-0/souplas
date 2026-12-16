import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Request

from souplas.api.dependencies import ContactDomain, CurrentPrincipal
from souplas.schemas.contact import (
    ContactDetail,
    ContactPage,
    ContactReceipt,
    ContactStatus,
    ContactSubmission,
    ContactTransition,
)

router = APIRouter()
editorial_router = APIRouter()


@router.post("/messages", response_model=ContactReceipt, status_code=201)
async def submit(
    body: ContactSubmission, request: Request, service: ContactDomain
) -> ContactReceipt:
    return await service.submit(body, request.client.host if request.client else "unknown")


@editorial_router.get("", response_model=ContactPage)
async def messages(
    service: ContactDomain,
    principal: CurrentPrincipal,
    status: ContactStatus | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ContactPage:
    return await service.list(principal, status, limit, offset)


@editorial_router.get("/{identifier}", response_model=ContactDetail)
async def message(
    identifier: uuid.UUID, service: ContactDomain, principal: CurrentPrincipal
) -> ContactDetail:
    return await service.get(principal, identifier)


@editorial_router.put("/{identifier}", response_model=ContactDetail)
async def transition(
    identifier: uuid.UUID,
    body: ContactTransition,
    service: ContactDomain,
    principal: CurrentPrincipal,
) -> ContactDetail:
    return await service.transition(principal, identifier, body)
