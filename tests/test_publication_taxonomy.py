"""Geographic and editorial validation is independent of user permissions."""

import uuid

import pytest
from pydantic import ValidationError

from souplas.domains.editorial.service import EditorialService
from souplas.models.editorial import Publication
from souplas.schemas.editorial import PublicationCreate, PublicationResponse, TaxonomyUpdate


@pytest.mark.parametrize(
    "scope,category,location",
    [
        ("regional", "politique", {"department_code": "HT-NE", "locality": "Fort-Liberté"}),
        ("national", "culture", {}),
        ("international", "sport", {"country_code": "FR", "locality": "Paris"}),
    ],
)
def test_taxonomy_accepts_all_scopes_and_shared_rubrics(
    scope: str, category: str, location: dict[str, str]
) -> None:
    publication = PublicationCreate.model_validate(
        {
            "source_report_id": uuid.uuid4(),
            "language": "fr",
            "slug": "article-de-test",
            "title": "Article de test",
            "excerpt": "Résumé",
            "body": "Contenu",
            "geographic_scope": scope,
            "category": category,
            "topics": ["environnement", "education"],
            **location,
        }
    )
    assert publication.category == category
    assert publication.topics == ["environnement", "education"]


@pytest.mark.parametrize(
    "scope,category,location,topics",
    [
        ("regional", "economie", {}, []),
        ("regional", "economie", {"department_code": "HT-XX"}, []),
        ("national", "politique", {"department_code": "HT-NE"}, []),
        ("national", "politique", {"locality": "Port-au-Prince"}, []),
        ("international", "sport", {}, []),
        ("international", "sport", {"country_code": "HT"}, []),
        ("regional", "vie-locale", {"department_code": "HT-NE"}, []),
        ("national", "politique", {}, ["sante", "sante"]),
    ],
)
def test_taxonomy_rejects_incomplete_or_incompatible_geography(
    scope: str, category: str, location: dict[str, str], topics: list[str]
) -> None:
    with pytest.raises(ValidationError):
        TaxonomyUpdate.model_validate(
            {
                "expected_version": 1,
                "geographic_scope": scope,
                "category": category,
                "topics": topics,
                **location,
            }
        )


@pytest.mark.parametrize(
    "category,expected_category,expected_legacy",
    [
        ("vie-locale", None, "vie-locale"),
        ("economie", "economie", None),
    ],
)
def test_restoring_pre_migration_regional_revision_requires_location_review(
    category: str, expected_category: str | None, expected_legacy: str | None
) -> None:
    old_revision = PublicationResponse.model_construct(
        geographic_scope="regional",
        category=category,
        topics=["environnement"],
        country_code=None,
        department_code=None,
        locality=None,
        legacy_category=None,
        geography_needs_review=False,
    )
    restored = Publication()
    EditorialService._restore_taxonomy(restored, old_revision)
    assert restored.country_code == "HT"
    assert restored.department_code is None
    assert restored.category == expected_category
    assert restored.legacy_category == expected_legacy
    assert restored.geography_needs_review is True
