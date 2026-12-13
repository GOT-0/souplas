"""Freeze editorial signatures and recover public content dates from release events."""

import hashlib
import json
from typing import Any

import sqlalchemy as sa
from alembic import op

revision = "0028_signatures_public_dates"
down_revision = "0027_language_media_release"
branch_labels = None
depends_on = None


# Frozen v1 fingerprint, independent of application changes.
def content_fingerprint(snapshot: dict[str, Any], language: str) -> str:
    translation = next(t for t in snapshot["translations"] if t["language"] == language)
    payload = {
        "translation": {k: translation[k] for k in ("slug", "title", "excerpt", "body")},
        "metadata": {
            k: snapshot.get(k)
            for k in (
                "signature",
                "geographic_scope",
                "category",
                "topics",
                "country_code",
                "department_code",
                "locality",
            )
        },
        "media": sorted(
            [
                {
                    k: m.get(k)
                    for k in (
                        "media_id",
                        "position",
                        "is_cover",
                        "alt_text",
                        "caption",
                        "credit",
                        "license",
                    )
                }
                for m in snapshot.get("media", [])
                if m["language"] == language
            ],
            key=lambda m: (m["position"], str(m["media_id"])),
        ),
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=True).encode()
    ).hexdigest()


def upgrade() -> None:
    op.add_column("editorial_publications", sa.Column("signature", sa.String(200)))
    op.add_column(
        "editorial_publications", sa.Column("first_published_at", sa.DateTime(timezone=True))
    )
    op.add_column("editorial_live_translations", sa.Column("signature", sa.String(200)))
    op.add_column(
        "editorial_translation_workflows",
        sa.Column("public_updated_at", sa.DateTime(timezone=True)),
    )
    op.add_column(
        "editorial_translation_workflows", sa.Column("content_fingerprint", sa.String(64))
    )
    connection = op.get_bind()
    # Use the existing check expression so all retained event types stay allowed.
    expression = connection.scalar(
        sa.text(
            "SELECT pg_get_expr(conbin,conrelid) FROM pg_constraint "
            "WHERE conrelid='editorial_events'::regclass "
            "AND conname='ck_editorial_events_action'"
        )
    )
    op.drop_constraint(op.f("ck_editorial_events_action"), "editorial_events", type_="check")
    op.create_check_constraint(
        op.f("ck_editorial_events_action"),
        "editorial_events",
        "action = 'publication.signature_updated' OR (" + expression + ")",
    )
    function = connection.scalar(
        sa.text("SELECT pg_get_functiondef('editorial_guard_release()'::regprocedure)")
    )
    function = function.replace(
        "AND t->>'body' = NEW.body",
        "AND t->>'body' = NEW.body "
        "AND (r.snapshot->>'signature') IS NOT DISTINCT FROM NEW.signature",
    )
    op.execute(function)
    # Do not infer a historical byline from today's editable profile name.
    # Old public rows keep NULL until a signed revision is explicitly published.
    history = connection.execute(
        sa.text("""
        SELECT e.publication_id, e.action, e.details, e.occurred_at, r.snapshot
        FROM editorial_events e JOIN editorial_revisions r
            ON r.publication_id=e.publication_id
            AND r.version=(e.details->>'approved_version')::integer
        WHERE e.action IN ('publication.published','translation.published')
        ORDER BY e.occurred_at, e.publication_id, e.version
    """)
    ).mappings()
    state = {}
    first_articles = {}
    for event in history:
        snapshot = event["snapshot"]
        if event["action"] == "translation.published":
            languages = [event["details"]["language"]]
        else:
            workflows = snapshot.get("translation_workflows", [])
            languages = (
                [w["language"] for w in workflows if w["status"] == "approved"]
                if workflows
                else [t["language"] for t in snapshot["translations"]]
            )
            first_articles.setdefault(event["publication_id"], event["occurred_at"])
        for language in languages:
            key = (event["publication_id"], language)
            fingerprint = content_fingerprint(snapshot, language)
            previous = state.get(key)
            first = previous[0] if previous else event["occurred_at"]
            updated = previous[1] if previous else None
            if previous and previous[2] != fingerprint:
                updated = event["occurred_at"]
            state[key] = (first, updated, fingerprint)
    for (publication_id, language), (first, updated, fingerprint) in state.items():
        connection.execute(
            sa.text(
                "UPDATE editorial_translation_workflows SET first_published_at=:first, "
                "public_updated_at=:updated, content_fingerprint=:fingerprint "
                "WHERE publication_id=:publication_id AND language=:language"
            ),
            dict(
                first=first,
                updated=updated,
                fingerprint=fingerprint,
                publication_id=publication_id,
                language=language,
            ),
        )
    for publication_id, first in first_articles.items():
        connection.execute(
            sa.text(
                "UPDATE editorial_publications SET first_published_at=:first "
                "WHERE id=:publication_id"
            ),
            dict(first=first, publication_id=publication_id),
        )


def downgrade() -> None:
    raise RuntimeError("Editorial signatures and historical dates must not be discarded")
