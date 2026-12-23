"""Track language approvals separately and protect each public snapshot."""

import sqlalchemy as sa
from alembic import op

revision = "0026_editorial_languages"
down_revision = "0025_public_page_audience"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "editorial_translation_workflows",
        sa.Column("publication_id", sa.UUID(), primary_key=True),
        sa.Column("language", sa.String(5), primary_key=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("assigned_to", sa.UUID()),
        sa.Column("source_version", sa.Integer()),
        sa.Column("instructions", sa.Text()),
        sa.Column("due_at", sa.DateTime(timezone=True)),
        sa.Column("submitted_by", sa.UUID()),
        sa.Column("approved_by", sa.UUID()),
        sa.Column("approved_version", sa.Integer()),
        sa.Column("published_version", sa.Integer()),
        sa.Column("first_published_at", sa.DateTime(timezone=True)),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(
            ["publication_id"], ["editorial_publications.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["assigned_to"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["submitted_by"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["approved_by"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["publication_id", "source_version"],
            ["editorial_revisions.publication_id", "editorial_revisions.version"],
            name="fk_translation_workflow_source_revision",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["publication_id", "approved_version"],
            ["editorial_revisions.publication_id", "editorial_revisions.version"],
            name="fk_translation_workflow_approved_revision",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["publication_id", "published_version"],
            ["editorial_revisions.publication_id", "editorial_revisions.version"],
            name="fk_translation_workflow_published_revision",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "language IN ('fr', 'ht', 'en')", name="ck_editorial_translation_workflows_language"
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'submitted', 'changes_requested', 'rejected', "
            "'approved', 'published', 'withdrawn')",
            name="ck_editorial_translation_workflows_status",
        ),
        sa.CheckConstraint(
            "(published_version IS NULL) = (published_at IS NULL)",
            name="ck_editorial_translation_workflows_release_pair",
        ),
    )
    op.create_index(
        "ix_editorial_translation_assignee",
        "editorial_translation_workflows",
        ["assigned_to", "status"],
    )
    op.drop_constraint(
        op.f("ck_editorial_publications_status"), "editorial_publications", type_="check"
    )
    op.create_check_constraint(
        op.f("ck_editorial_publications_status"),
        "editorial_publications",
        "status IN ('draft', 'submitted', 'changes_requested', 'rejected', "
        "'approved', 'published', 'withdrawn')",
    )
    # Backfill only editorial state. Never create a public row during migration.
    op.execute("""
        INSERT INTO editorial_translation_workflows
            (publication_id, language, status, submitted_by, approved_by,
             approved_version, published_version, first_published_at, published_at)
        SELECT t.publication_id, t.language,
            CASE WHEN l.id IS NOT NULL THEN 'published' ELSE p.status END,
            p.submitted_by,
            CASE WHEN l.id IS NOT NULL OR p.status = 'approved' THEN p.approved_by ELSE NULL END,
            CASE WHEN l.id IS NOT NULL THEN l.version
                 WHEN p.status = 'approved' THEN p.version ELSE NULL END,
            l.version,
            CASE WHEN l.id IS NOT NULL THEN p.published_at ELSE NULL END,
            CASE WHEN l.id IS NOT NULL THEN p.published_at ELSE NULL END
        FROM editorial_translations t
        JOIN editorial_publications p ON p.id = t.publication_id
        LEFT JOIN editorial_live_translations l
            ON l.publication_id = t.publication_id AND l.language = t.language
    """)
    op.execute("""
        UPDATE editorial_translation_workflows w
        SET first_published_at = history.first_at
        FROM (
            SELECT e.publication_id, t->>'language' AS language,
                min(e.occurred_at) AS first_at
            FROM editorial_events e
            JOIN editorial_revisions r
                ON r.publication_id = e.publication_id
                AND r.version = (e.details->>'approved_version')::integer
            CROSS JOIN LATERAL jsonb_array_elements(r.snapshot->'translations') t
            WHERE e.action = 'publication.published'
            GROUP BY e.publication_id, t->>'language'
        ) history
        WHERE history.publication_id = w.publication_id AND history.language = w.language
    """)
    op.execute("""
        UPDATE roles SET name = 'Rédacteur' WHERE code = 'editor'
    """)
    op.execute("""
        INSERT INTO roles (code, name, description, priority, is_system)
        VALUES ('translator', 'Traducteur', 'Traductions attribuées', 25, true)
        ON CONFLICT (code) DO NOTHING
    """)
    for code, description, roles in (
        (
            "translations.read_assigned",
            "Lire une traduction attribuée",
            ("translator", "editor", "admin", "super_admin"),
        ),
        (
            "translations.write_assigned",
            "Modifier une traduction attribuée",
            ("translator", "editor", "admin", "super_admin"),
        ),
        (
            "translations.submit_assigned",
            "Soumettre une traduction attribuée",
            ("translator", "editor", "admin", "super_admin"),
        ),
        ("translations.assign", "Attribuer une traduction", ("admin", "super_admin")),
        ("translations.review", "Examiner une traduction", ("admin", "super_admin")),
    ):
        op.execute(
            sa.text(
                "INSERT INTO permissions (code, description) VALUES "
                "(:code, :description) ON CONFLICT (code) DO NOTHING"
            ).bindparams(code=code, description=description)
        )
        for role in roles:
            op.execute(
                sa.text("""
                INSERT INTO role_permissions (role_id, permission_id)
                SELECT r.id, p.id FROM roles r CROSS JOIN permissions p
                WHERE r.code = :role AND p.code = :code
                ON CONFLICT (role_id, permission_id) DO NOTHING
            """).bindparams(role=role, code=code)
            )
    op.drop_constraint(op.f("ck_editorial_events_action"), "editorial_events", type_="check")
    op.create_check_constraint(
        op.f("ck_editorial_events_action"),
        "editorial_events",
        "action IN ('publication.created', 'taxonomy.updated', 'translation.added', "
        "'translation.updated', 'translation.assigned', 'translation.submitted', "
        "'translation.approved', 'translation.changes_requested', 'translation.rejected', "
        "'translation.published', 'translation.reopened', "
        "'translation.withdrawn', 'publication.restored', 'publication.submitted', "
        "'publication.approved', 'publication.changes_requested', 'publication.rejected', "
        "'publication.published', "
        "'publication.reopened', 'publication.withdrawn', 'media.attached', "
        "'media.updated', 'media.detached')",
    )
    op.execute("""
        CREATE OR REPLACE FUNCTION editorial_guard_release() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM editorial_revisions r
                JOIN editorial_translation_workflows w
                    ON w.publication_id = r.publication_id AND w.language = NEW.language
                CROSS JOIN LATERAL jsonb_array_elements(r.snapshot->'translations') t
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
                    AND t->>'language' = NEW.language AND t->>'slug' = NEW.slug
                    AND t->>'title' = NEW.title AND t->>'excerpt' = NEW.excerpt
                    AND t->>'body' = NEW.body
            ) THEN
                RAISE EXCEPTION 'Release must match an approved immutable translation';
            END IF;
            RETURN NEW;
        END;
        $$
    """)


def downgrade() -> None:
    raise RuntimeError("Editorial language state and audit must not be discarded")
