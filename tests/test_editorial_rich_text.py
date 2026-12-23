import pytest
from pydantic import ValidationError
from sqlalchemy import select, update
from sqlalchemy.exc import DBAPIError

from conftest import AuthDatabase, ReportingActors
from souplas.domains.editorial.errors import EditorialIncompleteDraft, EditorialVersionConflict
from souplas.domains.editorial.public import PublicPublicationService
from souplas.domains.editorial.service import EditorialService
from souplas.domains.identity.rbac import PermissionDenied
from souplas.models.editorial import LiveTranslation
from souplas.models.identity import Role, UserRole
from souplas.schemas.editorial import (
    PublicationCreate,
    PublicationReview,
    TranslationAssignment,
    TranslationCreate,
    TranslationReview,
    TranslationUpdate,
)
from souplas.schemas.rich_text import RichDocument
from test_editorial import publication
from test_media import upload_image


def paragraph(value: str, **extra):
    return {"type": "paragraph", "content": [{"type": "text", "text": value, **extra}]}


def document(*nodes):
    return {"type": "doc", "content": list(nodes)}


@pytest.mark.parametrize(
    "node",
    [
        {"type": "script", "text": "alert(1)"},
        {"type": "paragraph", "attrs": {"onclick": "alert(1)"}},
        paragraph("lien", marks=[{"type": "link", "attrs": {"href": "javascript:alert(1)"}}]),
        paragraph("lien", marks=[{"type": "link", "attrs": {"href": "data:text/html,test"}}]),
        paragraph("lien", marks=[{"type": "link", "attrs": {"href": "//example.org"}}]),
        paragraph(
            "lien", marks=[{"type": "link", "attrs": {"href": "https://user:pass@example.org"}}]
        ),
        {"type": "image", "attrs": {"src": "https://example.org/x.png", "alt": "Externe"}},
        {"type": ["paragraph"]},
        {
            "type": "table",
            "content": [
                {
                    "type": "tableRow",
                    "content": [
                        {
                            "type": "tableCell",
                            "attrs": {"colspan": 200},
                            "content": [paragraph("X")],
                        }
                    ],
                }
            ],
        },
    ],
)
def test_unsafe_rich_elements_are_rejected(node):
    with pytest.raises(ValidationError):
        RichDocument.model_validate(document(node))


def test_rich_text_preserves_literal_text_and_rejects_excessive_depth():
    literal = '<script>alert("test")</script> & <b>littéral</b>'
    parsed = RichDocument.model_validate(document(paragraph(literal)))
    assert parsed.plain_text() == literal
    node = paragraph("Texte")
    for _ in range(15):
        node = {"type": "blockquote", "content": [node]}
    with pytest.raises(ValidationError):
        RichDocument.model_validate(document(node))


def test_cover_cannot_also_be_embedded_in_the_body():
    media_id = "00000000-0000-4000-8000-000000000001"
    with pytest.raises(ValidationError, match="couverture"):
        PublicationCreate(
            language="fr",
            title="Article illustré",
            cover_media={"media_id": media_id, "alt_text": "Couverture"},
            body_document=document(
                {"type": "image", "attrs": {"media_id": media_id, "alt": "Dans le texte"}}
            ),
        )


async def test_references_required_and_plain_noop_does_not_create_revision(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
) -> None:
    a = reporting_actors
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        article = await service.create(
            a.editor.principal,
            PublicationCreate(
                language="fr",
                title="Travail original",
                slug="travail-original",
                excerpt="Résumé",
                body="<b>Texte littéral</b>",
                geographic_scope="national",
                category="societe",
            ),
        )
        with pytest.raises(EditorialIncompleteDraft):
            await service.submit(a.editor.principal, article.id, 1)
        same = await service.update_translation(
            a.editor.principal,
            article.id,
            "fr",
            TranslationUpdate(
                expected_version=1,
                slug="travail-original",
                title="Travail original",
                excerpt="Résumé",
                body="<b>Texte littéral</b>",
                body_document=RichDocument.model_validate(
                    document(paragraph("<b>Texte littéral</b>"))
                ),
            ),
        )
        assert same.version == 1 and same.translations[0].body_document is None
        change = TranslationUpdate(
            expected_version=1,
            slug="travail-original",
            title="Travail original",
            excerpt="Résumé",
            body="<b>Texte littéral</b>",
            public_references="Travail original de la rédaction, sans source externe.",
        )
        article = await service.update_translation(a.editor.principal, article.id, "fr", change)
        assert article.version == 2
        with pytest.raises(EditorialVersionConflict):
            await service.update_translation(a.editor.principal, article.id, "fr", change)
        assert (await service.submit(a.editor.principal, article.id, 2)).status == "submitted"


async def test_enriched_content_media_and_public_references_are_approved_together(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
) -> None:
    a = reporting_actors
    article = await publication(auth_db, a)
    asset = await upload_image(auth_db, a)
    rich = document(
        paragraph("Avant", marks=[{"type": "bold"}]),
        {
            "type": "image",
            "attrs": {
                "media_id": str(asset.id),
                "alt": "Image dans le texte",
                "caption": "Légende publique",
            },
        },
        paragraph("Après"),
    )
    references = document(
        paragraph(
            "Référence publique",
            marks=[{"type": "link", "attrs": {"href": "https://example.org/reference"}}],
        )
    )
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        article = await service.update_translation(
            a.editor.principal,
            article.id,
            "fr",
            TranslationUpdate(
                expected_version=article.version,
                slug="acces-eau",
                title="Acces a l'eau",
                excerpt="Enquête",
                body="Texte de secours ignoré",
                body_document=RichDocument.model_validate(rich),
                references_document=RichDocument.model_validate(references),
            ),
        )
        assert (
            "Avant" in article.translations[0].body
            and "secours" not in article.translations[0].body
        )
        assert article.media[0].alt_text == "Image dans le texte"
        assert article.translations[0].public_references == "Référence publique"
        article = await service.submit(a.editor.principal, article.id, article.version)
        article = await service.review(
            a.admin.principal,
            article.id,
            PublicationReview(expected_version=article.version, decision="approve"),
        )
        article = await service.publish(a.super_admin.principal, article.id, article.version)
    async with auth_db.factory() as session:
        public = await PublicPublicationService(session).get("fr", "acces-eau")
        assert public.body_document["content"][1]["type"] == "image"
        assert public.media[0].credit == asset.credit
        assert public.public_references == "Référence publique"
        assert "Notes originales" not in public.model_dump_json()
    with pytest.raises(DBAPIError, match="approved immutable translation"):
        async with auth_db.connection.begin_nested():
            await auth_db.connection.execute(
                update(LiveTranslation)
                .where(LiveTranslation.publication_id == article.id)
                .values(public_references="Source non validée")
            )


async def test_assigned_translator_can_only_reuse_media_from_its_assignment(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
) -> None:
    a = reporting_actors
    # Make a source containing an image, then assign its immutable release.
    article = await publication(auth_db, a)
    source_asset = await upload_image(auth_db, a)
    unrelated_asset = await upload_image(auth_db, a)
    role = await auth_db.connection.scalar(select(Role.id).where(Role.code == "translator"))
    await auth_db.connection.execute(
        UserRole.__table__.insert().values(user_id=a.reader.principal.user_id, role_id=role)
    )
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        source_doc = RichDocument.model_validate(
            document(
                paragraph("Original"),
                {
                    "type": "image",
                    "attrs": {"media_id": str(source_asset.id), "alt": "Image source"},
                },
            )
        )
        article = await service.update_translation(
            a.editor.principal,
            article.id,
            "fr",
            TranslationUpdate(
                expected_version=1,
                slug="acces-eau",
                title="Acces a l'eau",
                excerpt="Enquête",
                body="Original",
                body_document=source_doc,
            ),
        )
        article = await service.submit(a.editor.principal, article.id, article.version)
        article = await service.review(
            a.admin.principal,
            article.id,
            PublicationReview(expected_version=article.version, decision="approve"),
        )
        source_version = article.version
        article = await service.publish(a.super_admin.principal, article.id, article.version)
        article = await service.add_translation(
            a.editor.principal,
            article.id,
            TranslationCreate(
                expected_version=article.version,
                language="en",
                slug="water-access",
                title="Water access",
                excerpt="Summary",
                body="Text",
            ),
        )
        article = await service.assign_translation(
            a.admin.principal,
            article.id,
            "en",
            TranslationAssignment(
                expected_version=article.version,
                assigned_to=a.reader.principal.user_id,
                source_version=source_version,
            ),
        )

        def payload(media_id):
            return TranslationUpdate(
                expected_version=article.version,
                slug="water-access",
                title="Water access",
                excerpt="Summary",
                body="Translation",
                body_document=RichDocument.model_validate(
                    document(
                        paragraph("Translation"),
                        {
                            "type": "image",
                            "attrs": {"media_id": str(media_id), "alt": "Translated alternative"},
                        },
                    )
                ),
                public_references="Original translation by the editorial team.",
            )

        with pytest.raises(PermissionDenied):
            await service.update_assigned_translation(
                a.reader.principal, article.id, "en", payload(unrelated_asset.id)
            )
        assigned = await service.update_assigned_translation(
            a.reader.principal, article.id, "en", payload(source_asset.id)
        )
        assert len(assigned.media) == 1 and assigned.media[0].media_id == source_asset.id
        assert len(assigned.reference_media) == 1
        assert (
            await service.assigned_media_content(
                a.reader.principal, article.id, "en", source_asset.id
            )
        )[1] == "image/png"
        with pytest.raises(PermissionDenied):
            await service.assigned_media_content(
                a.reader.principal, article.id, "en", unrelated_asset.id
            )
        assigned = await service.submit_translation(
            a.reader.principal, article.id, "en", assigned.version
        )
        article = await service.review_translation(
            a.admin.principal,
            article.id,
            "en",
            TranslationReview(expected_version=assigned.version, decision="approve"),
        )
        await service.publish_translation(
            a.super_admin.principal, article.id, "en", article.version
        )
    async with auth_db.factory() as session:
        public = await PublicPublicationService(session).get("en", "water-access")
        assert public.body_document["content"][1]["attrs"]["alt"] == "Translated alternative"
