"""Editorial decisions and publication of an immutable approved revision."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_editorial_workflow"
down_revision: str | None = "0005_publications_revisions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CHECKS = {
    "status": "status IN ('draft', 'submitted', 'changes_requested', "
    "'approved', 'published', 'withdrawn')",
    "release_pair": "(published_version IS NULL) = (published_at IS NULL)",
    "release_version": "published_version IS NULL OR "
    "(published_version > 0 AND published_version < version)",
    "approval_pair": "(status IN ('approved', 'published')) = (approved_by IS NOT NULL)",
    "submission_actor": "status NOT IN ('submitted', 'approved', 'published') "
    "OR submitted_by IS NOT NULL",
    "independent_approval": "approved_by IS NULL OR "
    "(approved_by <> created_by AND approved_by <> submitted_by)",
}
BASE_ACTIONS = (
    "'publication.created', 'translation.added', 'translation.updated', 'publication.restored'"
)
WORKFLOW_ACTIONS = (
    "'publication.submitted', 'publication.approved', 'publication.changes_requested', "
    "'publication.published', 'publication.reopened', 'publication.withdrawn'"
)


def upgrade() -> None:
    for column in ("submitted_by", "approved_by"):
        op.add_column("editorial_publications", sa.Column(column, sa.UUID(), nullable=True))
        op.create_foreign_key(
            f"fk_editorial_publications_{column}_users",
            "editorial_publications",
            "users",
            [column],
            ["id"],
            ondelete="RESTRICT",
        )
        op.create_index(f"ix_editorial_publications_{column}", "editorial_publications", [column])
    op.add_column(
        "editorial_publications", sa.Column("published_version", sa.Integer(), nullable=True)
    )
    op.add_column(
        "editorial_publications",
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_editorial_publications_published_revision",
        "editorial_publications",
        "editorial_revisions",
        ["id", "published_version"],
        ["publication_id", "version"],
        ondelete="RESTRICT",
    )
    op.drop_constraint(
        op.f("ck_editorial_publications_status"), "editorial_publications", type_="check"
    )
    for name, expression in CHECKS.items():
        op.create_check_constraint(
            op.f(f"ck_editorial_publications_{name}"), "editorial_publications", expression
        )
    op.drop_constraint(op.f("ck_editorial_events_action"), "editorial_events", type_="check")
    op.create_check_constraint(
        op.f("ck_editorial_events_action"),
        "editorial_events",
        f"action IN ({BASE_ACTIONS}, {WORKFLOW_ACTIONS})",
    )
    op.create_table(
        "editorial_live_translations",
        sa.Column("id", sa.UUID(), primary_key=True, nullable=False),
        sa.Column("publication_id", sa.UUID(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("language", sa.String(5), nullable=False),
        sa.Column("slug", sa.String(160), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("excerpt", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["publication_id"], ["editorial_publications.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["publication_id", "version"],
            ["editorial_revisions.publication_id", "editorial_revisions.version"],
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("publication_id", "language", name="uq_editorial_live_language"),
        sa.UniqueConstraint("language", "slug", name="uq_editorial_live_slug"),
        sa.CheckConstraint(
            "language IN ('fr', 'ht', 'en')", name=op.f("ck_editorial_live_translations_language")
        ),
        sa.CheckConstraint(
            "version > 0", name=op.f("ck_editorial_live_translations_version_positive")
        ),
    )
    op.execute("""
        CREATE FUNCTION editorial_guard_release() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM editorial_revisions r,
                    LATERAL jsonb_array_elements(r.snapshot->'translations') t
                WHERE r.publication_id = NEW.publication_id AND r.version = NEW.version
                    AND r.snapshot->>'status' = 'approved'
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
    op.execute("""
        CREATE TRIGGER guard_release BEFORE INSERT OR UPDATE ON editorial_live_translations
        FOR EACH ROW EXECUTE FUNCTION editorial_guard_release()
    """)
    connection = op.get_bind()
    for code, description, roles in (
        ("publications.submit", "Soumettre a la validation editoriale", ("editor", "admin")),
        ("publications.review", "Approuver ou demander des corrections", ("editor", "admin")),
        ("publications.reopen", "Rouvrir une publication pour correction", ("editor", "admin")),
        ("publications.publish", "Mettre en ligne une revision approuvee", ("admin",)),
        ("publications.withdraw", "Retirer un article de la consultation publique", ("admin",)),
    ):
        connection.execute(
            sa.text(
                "INSERT INTO permissions (code, description) VALUES (:code, :description) "
                "ON CONFLICT (code) DO NOTHING"
            ),
            {"code": code, "description": description},
        )
        for role in roles:
            connection.execute(
                sa.text(
                    "INSERT INTO role_permissions (role_id, permission_id) "
                    "SELECT r.id, p.id FROM roles r CROSS JOIN permissions p "
                    "WHERE r.code = :role AND p.code = :code "
                    "ON CONFLICT (role_id, permission_id) DO NOTHING"
                ),
                {"role": role, "code": code},
            )


def downgrade() -> None:
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM editorial_publications)")):
        raise RuntimeError("Downgrade refused: editorial decisions and releases must be preserved.")
    op.drop_table("editorial_live_translations")
    op.execute("DROP FUNCTION editorial_guard_release()")
    op.drop_constraint(op.f("ck_editorial_events_action"), "editorial_events", type_="check")
    op.create_check_constraint(
        op.f("ck_editorial_events_action"), "editorial_events", f"action IN ({BASE_ACTIONS})"
    )
    for name in CHECKS:
        op.drop_constraint(
            op.f(f"ck_editorial_publications_{name}"), "editorial_publications", type_="check"
        )
    op.create_check_constraint(
        op.f("ck_editorial_publications_status"), "editorial_publications", "status = 'draft'"
    )
    op.drop_constraint(
        "fk_editorial_publications_published_revision", "editorial_publications", type_="foreignkey"
    )
    for column in ("submitted_by", "approved_by"):
        op.drop_constraint(
            f"fk_editorial_publications_{column}_users",
            "editorial_publications",
            type_="foreignkey",
        )
        op.drop_index(f"ix_editorial_publications_{column}", table_name="editorial_publications")
        op.drop_column("editorial_publications", column)
    op.drop_column("editorial_publications", "published_version")
    op.drop_column("editorial_publications", "published_at")
    # Keep the permission catalogue and existing custom grants.
