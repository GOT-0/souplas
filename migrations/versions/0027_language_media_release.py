"""Allow approved language snapshots to release their matching media."""

from alembic import op

revision = "0027_language_media_release"
down_revision = "0026_editorial_languages"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE OR REPLACE FUNCTION media_guard_attachment() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM media_assets WHERE id = NEW.media_id AND status = 'active')
            THEN RAISE EXCEPTION 'Attachment requires an active media'; END IF;
            IF TG_TABLE_NAME = 'editorial_live_media' THEN
                IF NOT EXISTS (
                    SELECT 1 FROM editorial_revisions r
                    JOIN editorial_translation_workflows w
                        ON w.publication_id = r.publication_id AND w.language = NEW.language
                    CROSS JOIN LATERAL jsonb_array_elements(r.snapshot->'media') m
                    WHERE r.publication_id = NEW.publication_id AND r.version = NEW.version
                        AND w.approved_version = NEW.version
                        AND (
                            EXISTS (
                                SELECT 1 FROM editorial_events e
                                WHERE e.publication_id = r.publication_id
                                    AND e.version = r.version
                                    AND e.action = 'publication.approved'
                                    AND r.snapshot->>'status' = 'approved'
                            )
                            OR EXISTS (
                                SELECT 1 FROM editorial_events e
                                WHERE e.publication_id = r.publication_id
                                    AND e.action = 'translation.approved'
                                    AND e.details->>'language' = NEW.language
                                    AND (e.details->>'approved_version')::integer = r.version
                            )
                        )
                        AND m->>'media_id' = NEW.media_id::text
                        AND m->>'language' = NEW.language
                        AND m->>'position' = NEW.position::text
                        AND m->>'is_cover' = NEW.is_cover::text
                        AND m->>'alt_text' = NEW.alt_text
                        AND (m->>'caption') IS NOT DISTINCT FROM NEW.caption
                ) THEN RAISE EXCEPTION 'Live media must match an approved revision'; END IF;
            END IF;
            RETURN NEW;
        END;
        $$
    """)


def downgrade() -> None:
    raise RuntimeError("Approved language media release must not be discarded")
