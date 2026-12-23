from datetime import date
from typing import Literal

from fastapi import APIRouter, Query

from souplas.api.dependencies import PublicPublicationsDomain
from souplas.api.routes.editorial import Limit, Offset
from souplas.schemas.editorial import (
    EditorialCategory,
    EditorialRubric,
    EditorialTopic,
    GeographicScope,
    Language,
    PublicPublicationCard,
    PublicPublicationPage,
    PublicPublicationResponse,
    PublicPublicationSummary,
)

router = APIRouter()
Continent = Literal["Africa", "America", "Antarctica", "Asia", "Europe", "Oceania"]


@router.get("/homepage", response_model=list[PublicPublicationCard])
async def homepage(
    language: Language, service: PublicPublicationsDomain
) -> list[PublicPublicationCard]:
    return await service.homepage(language)


@router.get("/geography/countries", response_model=list[dict[str, str]])
async def countries(service: PublicPublicationsDomain) -> list[dict[str, str]]:
    return await service.countries()


@router.get("/geography/departments", response_model=list[dict[str, str]])
async def departments(service: PublicPublicationsDomain) -> list[dict[str, str]]:
    return await service.departments()


@router.get("/search", response_model=PublicPublicationPage)
async def search_publications(
    service: PublicPublicationsDomain,
    language: Language = "fr",
    limit: Limit = 20,
    offset: Offset = 0,
    q: str | None = Query(default=None, max_length=120),
    rubric: EditorialRubric | None = None,
    geographic_scope: GeographicScope | None = None,
    department_code: str | None = Query(
        default=None, pattern=r"^HT-(AR|CE|GA|NI|ND|NE|NO|OU|SD|SE)$"
    ),
    country_code: str | None = Query(default=None, pattern=r"^[A-Z]{2}$"),
    continent: Continent | None = None,
    published_from: date | None = None,
    published_to: date | None = None,
) -> PublicPublicationPage:
    return await service.search_publications(
        language,
        limit,
        offset,
        q,
        rubric,
        geographic_scope,
        department_code,
        country_code,
        continent,
        published_from,
        published_to,
    )


@router.get("", response_model=list[PublicPublicationSummary])
async def publications(
    service: PublicPublicationsDomain,
    language: Language = "fr",
    limit: Limit = 20,
    offset: Offset = 0,
    geographic_scope: GeographicScope | None = None,
    category: EditorialCategory | None = None,
    topic: EditorialTopic | None = None,
    major_issues: bool = False,
    department_code: str | None = Query(
        default=None, pattern=r"^HT-(AR|CE|GA|NI|ND|NE|NO|OU|SD|SE)$"
    ),
    country_code: str | None = Query(default=None, pattern=r"^[A-Z]{2}$"),
    continent: Continent | None = None,
    published_from: date | None = None,
    published_to: date | None = None,
) -> list[PublicPublicationSummary]:
    return await service.list_publications(
        language,
        limit,
        offset,
        geographic_scope,
        category,
        topic,
        major_issues,
        department_code,
        country_code,
        continent,
        published_from,
        published_to,
    )


@router.get("/{language}/{slug}", response_model=PublicPublicationResponse)
async def publication(
    language: Language, slug: str, service: PublicPublicationsDomain
) -> PublicPublicationResponse:
    return await service.get(language, slug)
