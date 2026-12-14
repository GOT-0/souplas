"""Store safe rich documents and public references without copying private reporting notes."""

import hashlib
import json
from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0029_rich_text_references"
down_revision = "0028_signatures_public_dates"
branch_labels = None
depends_on = None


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
    base = hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=True).encode()
    ).hexdigest()
    enriched = {
        "v": 2,
        "base": base,
        "body_document": translation.get("body_document"),
        "public_references": translation.get("public_references", ""),
        "references_document": translation.get("references_document"),
    }
    return hashlib.sha256(
        json.dumps(enriched, sort_keys=True, ensure_ascii=True).encode()
    ).hexdigest()


def upgrade() -> None:
    for table in ("editorial_translations", "editorial_live_translations"):
        op.add_column(table, sa.Column("body_document", JSONB(none_as_null=True)))
        op.add_column(
            table, sa.Column("public_references", sa.Text(), nullable=False, server_default="")
        )
        op.add_column(table, sa.Column("references_document", JSONB(none_as_null=True)))
    connection = op.get_bind()
    function = connection.scalar(
        sa.text("SELECT pg_get_functiondef('editorial_guard_release()'::regprocedure)")
    )
    function = function.replace(
        "AND t->>'body' = NEW.body",
        """AND t->>'body' = NEW.body
        AND nullif(t->'body_document', 'null'::jsonb) IS NOT DISTINCT FROM NEW.body_document
        AND coalesce(t->>'public_references', '') = NEW.public_references
        AND nullif(t->'references_document', 'null'::jsonb)
            IS NOT DISTINCT FROM NEW.references_document""",
    )
    op.execute(function)
    # Rebase fingerprints for the last actual public snapshot of each language.
    # Keep first-publication and public-update dates unchanged during this upgrade.
    history = connection.execute(
        sa.text("""
        SELECT e.publication_id, e.action, e.details, r.snapshot
        FROM editorial_events e JOIN editorial_revisions r
          ON r.publication_id=e.publication_id
          AND r.version=(e.details->>'approved_version')::integer
        WHERE e.action IN ('publication.published','translation.published')
        ORDER BY e.occurred_at, e.publication_id, e.version
    """)
    ).mappings()
    latest = {}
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
        for language in languages:
            latest[event["publication_id"], language] = content_fingerprint(snapshot, language)
    for (publication_id, language), fingerprint in latest.items():
        connection.execute(
            sa.text(
                "UPDATE editorial_translation_workflows SET content_fingerprint=:fingerprint "
                "WHERE publication_id=:id AND language=:language"
            ),
            dict(fingerprint=fingerprint, id=publication_id, language=language),
        )


def downgrade() -> None:
    raise RuntimeError("Public references and rich editorial content must not be discarded")
