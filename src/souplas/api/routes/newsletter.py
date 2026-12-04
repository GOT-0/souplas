import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import HTMLResponse

from souplas.api.dependencies import CurrentPrincipal, NewsletterDomain, SubscriptionDomain
from souplas.api.newsletter_pages import action_page
from souplas.api.routes.editorial import Limit, Offset
from souplas.schemas.community import Language, VersionInput
from souplas.schemas.newsletter import (
    CampaignCancel,
    CampaignContent,
    CampaignResponse,
    CampaignUpdate,
    NewsletterEventResponse,
    NewsletterTokenInput,
    SubscriberResponse,
    SubscriptionInput,
)

router = APIRouter()


@router.get("/account")
async def account_subscription(
    service: SubscriptionDomain, principal: CurrentPrincipal
) -> dict[str, str | None]:
    return await service.account_status(principal)


@router.post("/account", status_code=202)
async def account_subscribe(
    service: SubscriptionDomain, principal: CurrentPrincipal
) -> dict[str, str | None]:
    return await service.account_subscribe(principal)


@router.delete("/account", status_code=204)
async def account_unsubscribe(service: SubscriptionDomain, principal: CurrentPrincipal) -> Response:
    await service.account_unsubscribe(principal)
    return Response(status_code=204)


async def public_limit(request: Request, service: SubscriptionDomain) -> None:
    address = request.client.host if request.client else "unknown"
    await service.auth.rate_limit(f"newsletter-ip:{address}", 30, 60)


PublicLimit = Annotated[None, Depends(public_limit)]


@router.post("/subscribe", status_code=202)
async def subscribe(
    body: SubscriptionInput, service: SubscriptionDomain, _: PublicLimit
) -> dict[str, str]:
    await service.subscribe(str(body.email), body.language)
    return {"message": "Si necessaire, un email vous permettra de confirmer votre abonnement."}


@router.post("/confirm")
async def confirm(
    body: NewsletterTokenInput, service: SubscriptionDomain, _: PublicLimit
) -> dict[str, str]:
    await service.confirm(body.token.get_secret_value())
    return {"message": "Abonnement confirme."}


@router.post("/unsubscribe")
async def unsubscribe(
    body: NewsletterTokenInput, service: SubscriptionDomain, _: PublicLimit
) -> dict[str, str]:
    await service.unsubscribe(body.token.get_secret_value())
    return {"message": "Desabonnement enregistre."}


@router.get("/confirm", response_class=HTMLResponse, include_in_schema=False)
async def confirm_page() -> HTMLResponse:
    return action_page("confirm")


@router.get("/unsubscribe", response_class=HTMLResponse, include_in_schema=False)
async def unsubscribe_page() -> HTMLResponse:
    return action_page("unsubscribe")


@router.post("/campaigns", response_model=CampaignResponse, status_code=201)
async def create_campaign(
    body: CampaignContent, service: NewsletterDomain, principal: CurrentPrincipal
) -> CampaignResponse:
    return await service.create(principal, body)


@router.get("/campaigns", response_model=list[CampaignResponse])
async def campaigns(
    service: NewsletterDomain, principal: CurrentPrincipal, limit: Limit = 20, offset: Offset = 0
) -> list[CampaignResponse]:
    return await service.list_campaigns(principal, limit, offset)


@router.get("/campaigns/{campaign_id}", response_model=CampaignResponse)
async def campaign(
    campaign_id: uuid.UUID, service: NewsletterDomain, principal: CurrentPrincipal
) -> CampaignResponse:
    return await service.get(principal, campaign_id)


@router.put("/campaigns/{campaign_id}", response_model=CampaignResponse)
async def update_campaign(
    campaign_id: uuid.UUID,
    body: CampaignUpdate,
    service: NewsletterDomain,
    principal: CurrentPrincipal,
) -> CampaignResponse:
    return await service.update(principal, campaign_id, body)


@router.post("/campaigns/{campaign_id}/queue", response_model=CampaignResponse)
async def queue_campaign(
    campaign_id: uuid.UUID,
    body: VersionInput,
    service: NewsletterDomain,
    principal: CurrentPrincipal,
) -> CampaignResponse:
    return await service.queue(principal, campaign_id, body.expected_version)


@router.post("/campaigns/{campaign_id}/cancel", response_model=CampaignResponse)
async def cancel_campaign(
    campaign_id: uuid.UUID,
    body: CampaignCancel,
    service: NewsletterDomain,
    principal: CurrentPrincipal,
) -> CampaignResponse:
    return await service.cancel(principal, campaign_id, body)


@router.get("/campaigns/{campaign_id}/events", response_model=list[NewsletterEventResponse])
async def campaign_events(
    campaign_id: uuid.UUID,
    service: NewsletterDomain,
    principal: CurrentPrincipal,
    limit: Limit = 20,
    offset: Offset = 0,
) -> list[NewsletterEventResponse]:
    return await service.events(principal, campaign_id, limit, offset)


@router.get("/subscribers", response_model=list[SubscriberResponse])
async def subscribers(
    service: NewsletterDomain,
    principal: CurrentPrincipal,
    status: Literal["pending", "active", "unsubscribed"] | None = None,
    language: Language | None = None,
    limit: Limit = 20,
    offset: Offset = 0,
) -> list[SubscriberResponse]:
    return await service.subscribers(principal, status, language, limit, offset)


@router.get("/subscribers/{subscriber_id}/events", response_model=list[NewsletterEventResponse])
async def subscription_events(
    subscriber_id: uuid.UUID,
    service: NewsletterDomain,
    principal: CurrentPrincipal,
    limit: Limit = 20,
    offset: Offset = 0,
) -> list[NewsletterEventResponse]:
    return await service.subscription_events(principal, subscriber_id, limit, offset)
