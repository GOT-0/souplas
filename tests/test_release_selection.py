import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from sqlalchemy import func, select

from conftest import AuthDatabase, ReportingActors
from souplas.api.dependencies import get_auth_service
from souplas.domains.editorial.public import PublicPublicationService
from souplas.domains.editorial.service import EditorialService
from souplas.domains.media.errors import MediaError
from souplas.domains.media.service import MediaService
from souplas.main import create_app
from souplas.models.editorial import (
    LiveTranslation,
    Publication,
    PublicationEvent,
    TranslationWorkflow,
)
from souplas.schemas.editorial import (
    PublicationAction,
    PublicationPublish,
    PublicationReview,
    ReleaseSelection,
    SignatureUpdate,
    TranslationAssignment,
    TranslationCreate,
    TranslationReview,
)
from test_editorial_workflow import approved
from test_media import upload_image


async def prepared_group(db: AuthDatabase, actors: ReportingActors, media_id=None, approve_ht=True):
    article = await approved(db, actors)
    source_version = article.version
    async with db.service() as auth:
        service = EditorialService(auth)
        for language in ("en", "ht"):
            extra = {}
            if media_id and language == "en":
                extra["body_document"] = {
                    "type": "doc",
                    "content": [
                        {
                            "type": "paragraph",
                            "content": [{"type": "text", "text": "Approved text"}],
                        },
                        {
                            "type": "image",
                            "attrs": {"media_id": str(media_id), "alt": "Approved image"},
                        },
                    ],
                }
            article = await service.add_translation(
                actors.editor.principal,
                article.id,
                TranslationCreate(
                    expected_version=article.version,
                    language=language,
                    slug=f"article-{language}",
                    title=f"Approved {language}",
                    excerpt="Approved summary",
                    body="Approved text",
                    public_references="Fiction : original editorial work.",
                    **extra,
                ),
            )
            if language == "ht" and not approve_ht:
                continue
            article = await service.assign_translation(
                actors.admin.principal,
                article.id,
                language,
                TranslationAssignment(
                    expected_version=article.version,
                    assigned_to=actors.editor.principal.user_id,
                    source_version=source_version,
                ),
            )
            assigned = await service.submit_translation(
                actors.editor.principal, article.id, language, article.version
            )
            article = await service.review_translation(
                actors.admin.principal,
                article.id,
                language,
                TranslationReview(expected_version=assigned.version, decision="approve"),
            )
    return article


@pytest.mark.parametrize(
    "changes",
    [
        {"confirm_publication": False},
        {"confirm_publication": None},
        {"selections": []},
        {"selections": [{"language": "es", "approved_version": 3}]},
        {"selections": [{"language": "fr", "approved_version": 0}]},
        {"selections": [{"language": "fr", "approved_version": 3}] * 2},
        {"selections": [{"language": "fr", "approved_version": 3}] * 4},
    ],
)
def test_release_requires_confirmation_and_distinct_approved_versions(changes):
    with pytest.raises(ValidationError):
        PublicationPublish.model_validate(
            {
                "expected_version": 4,
                "confirm_publication": True,
                "selections": [{"language": "fr", "approved_version": 3}],
                **changes,
            }
        )


async def test_selection_uses_each_approved_snapshot_and_preserves_other_languages(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
):
    a = reporting_actors
    article = await prepared_group(auth_db, a)
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        # New original metadata must not replace the already approved English byline.
        article = await service.reopen(
            a.editor.principal,
            article.id,
            PublicationAction(expected_version=article.version, reason="Signature corrigée"),
        )
        article = await service.update_signature(
            a.editor.principal,
            article.id,
            SignatureUpdate(
                expected_version=article.version,
                signature="Rédaction corrigée",
                reason="Signature publique",
            ),
        )
        article = await service.submit(a.editor.principal, article.id, article.version)
        article = await service.review(
            a.admin.principal,
            article.id,
            PublicationReview(expected_version=article.version, decision="approve"),
        )
        plan = await service.release_plan(a.super_admin.principal, article.id)
        choices = {item.language: item for item in plan.languages}
        assert plan.original_required and set(choices) == {"fr", "en", "ht"}
        assert choices["fr"].signature == "Rédaction corrigée"
        assert choices["en"].signature != choices["fr"].signature
        assert any("version originale approuvée" in value for value in choices["en"].warnings)
        selected = [
            ReleaseSelection(language=lang, approved_version=choices[lang].approved_version)
            for lang in ("fr", "en")
        ]
        article = await service.release(
            a.super_admin.principal,
            article.id,
            PublicationPublish(
                expected_version=plan.expected_version,
                selections=selected,
                confirm_publication=True,
            ),
        )
        assert article.version == plan.expected_version + 2
        assert {row.language: row.published_version for row in article.translation_workflows} == {
            "fr": choices["fr"].approved_version,
            "en": choices["en"].approved_version,
            "ht": None,
        }
        events = await service.events(a.super_admin.principal, article.id, 100, 0)
        releases = [event for event in events if event.action.endswith(".published")]
        assert len(releases) == 2
        assert releases[0].details["release_batch_id"] == releases[1].details["release_batch_id"]
        assert all(event.details["confirmed"] is True for event in releases)
        assert releases[0].details["selected_versions"] == {
            item.language: item.approved_version for item in selected
        }
    async with auth_db.factory() as session:
        public = PublicPublicationService(session)
        french = await public.get("fr", "acces-eau")
        english = await public.get("en", "article-en")
        assert french.author_display_name == "Rédaction corrigée"
        assert english.author_display_name == choices["en"].signature
    before = (
        await auth_db.connection.execute(
            select(
                LiveTranslation.id,
                LiveTranslation.language,
                LiveTranslation.version,
                TranslationWorkflow.first_published_at,
                TranslationWorkflow.public_updated_at,
            ).join(
                TranslationWorkflow,
                (TranslationWorkflow.publication_id == LiveTranslation.publication_id)
                & (TranslationWorkflow.language == LiveTranslation.language),
            )
        )
    ).all()
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        plan = await service.release_plan(a.super_admin.principal, article.id)
        assert not plan.original_required and [item.language for item in plan.languages] == ["ht"]
        await service.release(
            a.super_admin.principal,
            article.id,
            PublicationPublish(
                expected_version=plan.expected_version,
                confirm_publication=True,
                selections=[
                    ReleaseSelection(language="ht", approved_version=choices["ht"].approved_version)
                ],
            ),
        )
    after = (
        await auth_db.connection.execute(
            select(
                LiveTranslation.id,
                LiveTranslation.language,
                LiveTranslation.version,
                TranslationWorkflow.first_published_at,
                TranslationWorkflow.public_updated_at,
            )
            .join(
                TranslationWorkflow,
                (TranslationWorkflow.publication_id == LiveTranslation.publication_id)
                & (TranslationWorkflow.language == LiveTranslation.language),
            )
            .where(LiveTranslation.language != "ht")
        )
    ).all()
    assert sorted(before) == sorted(after)


async def test_http_release_rejects_unconfirmed_stale_or_unapproved_choices(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
):
    a = reporting_actors
    article = await prepared_group(auth_db, a, approve_ht=False)
    app = create_app()

    async def auth_override():
        async with auth_db.service() as auth:
            yield auth

    app.dependency_overrides[get_auth_service] = auth_override
    path = f"/api/v1/editorial/publications/{article.id}"
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        for actor in (a.reader, a.editor, a.admin):
            assert (
                await client.get(path + "/release-plan", headers=actor.headers)
            ).status_code == 403
        plan = (await client.get(path + "/release-plan", headers=a.super_admin.headers)).json()
        versions = {item["language"]: item["approved_version"] for item in plan["languages"]}
        valid = {
            "expected_version": article.version,
            "confirm_publication": True,
            "selections": [{"language": "fr", "approved_version": versions["fr"]}],
        }
        assert (
            await client.post(
                path + "/publish",
                headers=a.super_admin.headers,
                json={"expected_version": article.version},
            )
        ).status_code == 422
        assert (
            await client.post(
                path + "/publish",
                headers=a.super_admin.headers,
                json={**valid, "confirm_publication": False},
            )
        ).status_code == 422
        assert (
            await client.post(path + "/publish", headers=a.admin.headers, json=valid)
        ).status_code == 403
        for invalid in (
            {**valid, "expected_version": article.version - 1},
            {**valid, "selections": [{"language": "fr", "approved_version": versions["fr"] + 1}]},
            {**valid, "selections": [{"language": "en", "approved_version": versions["en"]}]},
            {
                **valid,
                "selections": [
                    {"language": "fr", "approved_version": versions["fr"]},
                    {"language": "ht", "approved_version": 1},
                ],
            },
        ):
            assert (
                await client.post(path + "/publish", headers=a.super_admin.headers, json=invalid)
            ).status_code == 409
        assert (
            await auth_db.connection.scalar(select(func.count()).select_from(LiveTranslation)) == 0
        )
        assert (
            await auth_db.connection.scalar(
                select(Publication.version).where(Publication.id == article.id)
            )
            == article.version
        )
        response = await client.post(path + "/publish", headers=a.super_admin.headers, json=valid)
        assert response.status_code == 200
        assert (
            await auth_db.connection.scalar(select(func.count()).select_from(LiveTranslation)) == 1
        )
        translation = {
            "expected_version": response.json()["version"],
            "approved_version": versions["en"],
        }
        assert (
            await client.post(
                path + "/translations/en/publish", headers=a.super_admin.headers, json=translation
            )
        ).status_code == 422
        assert (
            await client.post(
                path + "/translations/en/publish",
                headers=a.super_admin.headers,
                json={**translation, "confirm_publication": True},
            )
        ).status_code == 200


async def test_unavailable_media_and_late_failure_leave_the_whole_bundle_private(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    monkeypatch,
):
    a = reporting_actors
    asset = await upload_image(auth_db, a)
    article = await prepared_group(auth_db, a, asset.id)
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        article = await service.reopen(
            a.editor.principal,
            article.id,
            PublicationAction(expected_version=article.version, reason="Préparer une correction"),
        )
        article = await service.detach_media(
            a.editor.principal,
            article.id,
            "en",
            asset.id,
            PublicationAction(
                expected_version=article.version, reason="Retirer l’association de travail"
            ),
        )
        article = await service.submit(a.editor.principal, article.id, article.version)
        article = await service.review(
            a.admin.principal,
            article.id,
            PublicationReview(expected_version=article.version, decision="approve"),
        )
        plan = await service.release_plan(a.super_admin.principal, article.id)
        data = PublicationPublish(
            expected_version=plan.expected_version,
            confirm_publication=True,
            selections=[
                ReleaseSelection(language=t.language, approved_version=t.approved_version)
                for t in plan.languages
            ],
        )
        archive_scope = await auth_db.connection.begin_nested()
        try:
            await MediaService(auth).archive(
                a.super_admin.principal,
                asset.id,
                PublicationAction(
                    expected_version=asset.version, reason="Archiver un média non associé"
                ),
            )
            blocked = await service.release_plan(a.super_admin.principal, article.id)
            assert not next(t for t in blocked.languages if t.language == "en").can_publish
            with pytest.raises(MediaError):
                await service.release(a.super_admin.principal, article.id, data)
        finally:
            await archive_scope.rollback()
            auth.session.expire_all()
        publish_translation = service.publish_translation
        attempted = []

        async def fail_last(principal, publication_id, language, expected_version, **kwargs):
            attempted.append(language)
            if language == "ht":
                assert (
                    await auth.session.scalar(select(func.count()).select_from(LiveTranslation))
                    == 2
                )
                raise MediaError()
            return await publish_translation(
                principal, publication_id, language, expected_version, **kwargs
            )

        monkeypatch.setattr(service, "publish_translation", fail_last)
        with pytest.raises(MediaError):
            await service.release(a.super_admin.principal, article.id, data)
        assert attempted == ["en", "ht"]
    assert await auth_db.connection.scalar(select(func.count()).select_from(LiveTranslation)) == 0
    assert (
        await auth_db.connection.scalar(
            select(Publication.version).where(Publication.id == article.id)
        )
        == article.version
    )
    assert set(
        await auth_db.connection.scalars(
            select(TranslationWorkflow.status).where(
                TranslationWorkflow.publication_id == article.id
            )
        )
    ) == {"approved"}
    assert (
        await auth_db.connection.scalar(
            select(func.count())
            .select_from(PublicationEvent)
            .where(PublicationEvent.action.in_(("publication.published", "translation.published")))
        )
        == 0
    )
