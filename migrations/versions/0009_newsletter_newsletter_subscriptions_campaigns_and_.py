"""Newsletter subscriptions campaigns and persistent delivery queue

Revision ID: 0009_newsletter
Revises: 0008_community
Create Date: 2026-10-07 16:46:57.289029
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0009_newsletter"
down_revision: str | None = "0008_community"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def install_guards() -> None:
    for table in ("newsletter_subscriber_events", "newsletter_campaign_events"):
        op.execute(
            f"CREATE TRIGGER keep_history BEFORE UPDATE OR DELETE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION editorial_keep_history()"
        )
    op.execute("""
        CREATE FUNCTION newsletter_guard_subscriber() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'Subscription consent history must be retained';
            END IF;
            IF NEW.email IS DISTINCT FROM OLD.email OR NEW.id <> OLD.id
                OR NEW.created_at IS DISTINCT FROM OLD.created_at
                OR NEW.version <> OLD.version + 1 THEN
                RAISE EXCEPTION 'Invalid subscription revision';
            END IF;
            IF (OLD.status = 'active' AND NEW.status <> 'unsubscribed')
                OR (OLD.status = 'unsubscribed' AND NEW.status <> 'pending')
                OR (OLD.status = 'pending'
                    AND NEW.status NOT IN ('pending','active','unsubscribed'))
            THEN RAISE EXCEPTION 'Invalid subscription transition'; END IF;
            IF NEW.generation <> OLD.generation + (CASE
                WHEN NEW.status IN ('active','unsubscribed') THEN 1 ELSE 0 END)
            THEN RAISE EXCEPTION 'Invalid delivery consent generation'; END IF;
            RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER guard_subscriber BEFORE UPDATE OR DELETE ON newsletter_subscribers
        FOR EACH ROW EXECUTE FUNCTION newsletter_guard_subscriber()
    """)
    op.execute("""
        CREATE FUNCTION newsletter_guard_campaign() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN RAISE EXCEPTION 'Campaign history must be retained'; END IF;
            IF NEW.id <> OLD.id OR NEW.created_by <> OLD.created_by
                OR NEW.created_at IS DISTINCT FROM OLD.created_at
                OR NEW.version <> OLD.version + 1 OR OLD.status = 'cancelled' THEN
                RAISE EXCEPTION 'Invalid campaign revision';
            END IF;
            IF OLD.status = 'queued' THEN
                IF NEW.status <> 'cancelled' OR
                    (to_jsonb(NEW) - ARRAY['status','version','updated_at']) IS DISTINCT FROM
                    (to_jsonb(OLD) - ARRAY['status','version','updated_at']) THEN
                    RAISE EXCEPTION 'Released campaigns are immutable';
                END IF;
            END IF;
            RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER guard_campaign BEFORE UPDATE OR DELETE ON newsletter_campaigns
        FOR EACH ROW EXECUTE FUNCTION newsletter_guard_campaign()
    """)
    op.execute("""
        CREATE FUNCTION newsletter_guard_article() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE campaign newsletter_campaigns%ROWTYPE;
        BEGIN
            IF TG_OP = 'UPDATE' THEN RAISE EXCEPTION 'Replace draft articles instead'; END IF;
            IF TG_OP = 'DELETE' THEN
                SELECT * INTO campaign FROM newsletter_campaigns
                    WHERE id = OLD.campaign_id FOR UPDATE;
            ELSE
                SELECT * INTO campaign FROM newsletter_campaigns
                    WHERE id = NEW.campaign_id FOR UPDATE;
            END IF;
            IF campaign.status <> 'draft' THEN
                RAISE EXCEPTION 'Released articles are immutable'; END IF;
            IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
            IF NOT EXISTS (
                SELECT 1 FROM editorial_live_translations t JOIN editorial_publications p
                    ON p.id = t.publication_id WHERE p.id = NEW.publication_id
                    AND p.published_at IS NOT NULL AND p.published_version = t.version
                    AND t.version = NEW.source_revision AND t.language = campaign.language
                    AND t.slug = NEW.slug AND t.title = NEW.title AND t.excerpt = NEW.excerpt
            ) THEN RAISE EXCEPTION 'Newsletter requires the approved live article'; END IF;
            RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER guard_article BEFORE INSERT OR UPDATE OR DELETE ON newsletter_articles
        FOR EACH ROW EXECUTE FUNCTION newsletter_guard_article()
    """)
    op.execute("""
        CREATE FUNCTION newsletter_guard_delivery() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN RAISE EXCEPTION 'Delivery history must be retained'; END IF;
            IF OLD.status <> 'pending' OR
                (to_jsonb(NEW) - ARRAY['status','attempts','next_attempt_at','lease_id',
                    'locked_until','delivered_at','last_error','payload_ciphertext'])
                IS DISTINCT FROM
                (to_jsonb(OLD) - ARRAY['status','attempts','next_attempt_at','lease_id',
                    'locked_until','delivered_at','last_error','payload_ciphertext']) THEN
                RAISE EXCEPTION 'Delivery source and terminal states are immutable';
            END IF;
            IF NEW.payload_ciphertext IS DISTINCT FROM OLD.payload_ciphertext
                AND NEW.payload_ciphertext IS NOT NULL THEN
                RAISE EXCEPTION 'Encrypted delivery payload is immutable';
            END IF;
            RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER guard_delivery BEFORE UPDATE OR DELETE ON newsletter_deliveries
        FOR EACH ROW EXECUTE FUNCTION newsletter_guard_delivery()
    """)
    connection = op.get_bind()
    for code, description, roles in (
        ("newsletter.read", "Consulter les campagnes et leur historique", ("editor", "admin")),
        ("newsletter.write", "Preparer les campagnes", ("editor", "admin")),
        ("newsletter.send", "Valider ou annuler un envoi", ("admin",)),
        ("newsletter.subscribers.read", "Consulter les abonnements et consentements", ("admin",)),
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


def upgrade() -> None:
    # ### commands auto generated by Alembic - please adjust! ###
    op.create_table(
        "newsletter_subscribers",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("email", postgresql.CITEXT(), nullable=False),
        sa.Column("language", sa.String(length=5), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="pending", nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("generation", sa.Integer(), server_default="0", nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("unsubscribed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("unsubscribe_hash", sa.String(length=64), nullable=True),
        sa.Column("unsubscribe_ciphertext", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "language IN ('fr','ht','en')", name=op.f("ck_newsletter_subscribers_language")
        ),
        sa.CheckConstraint(
            "status <> 'active' OR (confirmed_at IS NOT NULL AND unsubscribe_hash IS NOT NULL "
            "AND unsubscribe_ciphertext IS NOT NULL)",
            name=op.f("ck_newsletter_subscribers_confirmed_consent"),
        ),
        sa.CheckConstraint(
            "status <> 'unsubscribed' OR unsubscribed_at IS NOT NULL",
            name=op.f("ck_newsletter_subscribers_unsubscribed"),
        ),
        sa.CheckConstraint(
            "status IN ('pending','active','unsubscribed')",
            name=op.f("ck_newsletter_subscribers_status"),
        ),
        sa.CheckConstraint(
            "version > 0 AND generation >= 0",
            name=op.f("ck_newsletter_subscribers_version_positive"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_newsletter_subscribers")),
        sa.UniqueConstraint("email", name=op.f("uq_newsletter_subscribers_email")),
        sa.UniqueConstraint(
            "unsubscribe_hash", name=op.f("uq_newsletter_subscribers_unsubscribe_hash")
        ),
    )
    op.create_index(
        "ix_newsletter_subscribers_audience",
        "newsletter_subscribers",
        ["status", "language", "id"],
        unique=False,
    )
    op.create_table(
        "newsletter_campaigns",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_by", sa.UUID(), nullable=False),
        sa.Column("language", sa.String(length=5), nullable=False),
        sa.Column("subject", sa.String(length=200), nullable=False),
        sa.Column("introduction", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="draft", nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("queued_by", sa.UUID(), nullable=True),
        sa.Column("queued_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("recipient_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "language IN ('fr','ht','en')", name=op.f("ck_newsletter_campaigns_language")
        ),
        sa.CheckConstraint(
            "status <> 'queued' OR queued_by IS NOT NULL",
            name=op.f("ck_newsletter_campaigns_queue_actor"),
        ),
        sa.CheckConstraint(
            "status IN ('draft','queued','cancelled')", name=op.f("ck_newsletter_campaigns_status")
        ),
        sa.CheckConstraint(
            "(queued_by IS NULL) = (queued_at IS NULL)",
            name=op.f("ck_newsletter_campaigns_queue_pair"),
        ),
        sa.CheckConstraint(
            "queued_by IS NULL OR queued_by <> created_by",
            name=op.f("ck_newsletter_campaigns_independent_release"),
        ),
        sa.CheckConstraint(
            "version > 0 AND recipient_count >= 0",
            name=op.f("ck_newsletter_campaigns_version_positive"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_newsletter_campaigns_created_by_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["queued_by"],
            ["users.id"],
            name=op.f("fk_newsletter_campaigns_queued_by_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_newsletter_campaigns")),
    )
    op.create_index(
        "ix_newsletter_campaigns_created",
        "newsletter_campaigns",
        ["created_at", "id"],
        unique=False,
    )
    op.create_index(
        "ix_newsletter_campaigns_creator", "newsletter_campaigns", ["created_by"], unique=False
    )
    op.create_index(
        "ix_newsletter_campaigns_queue_actor", "newsletter_campaigns", ["queued_by"], unique=False
    )
    op.create_table(
        "newsletter_confirmations",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("subscriber_id", sa.UUID(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["subscriber_id"],
            ["newsletter_subscribers.id"],
            name=op.f("fk_newsletter_confirmations_subscriber_id_newsletter_subscribers"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_newsletter_confirmations")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_newsletter_confirmations_token_hash")),
    )
    op.create_index(
        "ix_newsletter_confirmations_subscriber",
        "newsletter_confirmations",
        ["subscriber_id"],
        unique=False,
    )
    op.create_table(
        "newsletter_subscriber_events",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("subscriber_id", sa.UUID(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(length=40), nullable=False),
        sa.Column("details", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "action IN ('subscription.requested','subscription.confirmed',"
            "'subscription.unsubscribed')",
            name=op.f("ck_newsletter_subscriber_events_action"),
        ),
        sa.CheckConstraint(
            "version > 0", name=op.f("ck_newsletter_subscriber_events_version_positive")
        ),
        sa.ForeignKeyConstraint(
            ["subscriber_id"],
            ["newsletter_subscribers.id"],
            name=op.f("fk_newsletter_subscriber_events_subscriber_id_newsletter_subscribers"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_newsletter_subscriber_events")),
        sa.UniqueConstraint(
            "subscriber_id", "version", name="uq_newsletter_subscriber_events_version"
        ),
    )
    op.create_table(
        "newsletter_campaign_events",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("campaign_id", sa.UUID(), nullable=False),
        sa.Column("actor_id", sa.UUID(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(length=40), nullable=False),
        sa.Column("details", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "action IN ('campaign.created','campaign.updated','campaign.queued',"
            "'campaign.cancelled')",
            name=op.f("ck_newsletter_campaign_events_action"),
        ),
        sa.CheckConstraint(
            "version > 0", name=op.f("ck_newsletter_campaign_events_version_positive")
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
            name=op.f("fk_newsletter_campaign_events_actor_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["campaign_id"],
            ["newsletter_campaigns.id"],
            name=op.f("fk_newsletter_campaign_events_campaign_id_newsletter_campaigns"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_newsletter_campaign_events")),
        sa.UniqueConstraint("campaign_id", "version", name="uq_newsletter_campaign_events_version"),
    )
    op.create_index(
        "ix_newsletter_campaign_events_actor",
        "newsletter_campaign_events",
        ["actor_id"],
        unique=False,
    )
    op.create_table(
        "newsletter_deliveries",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("subscriber_id", sa.UUID(), nullable=False),
        sa.Column("campaign_id", sa.UUID(), nullable=True),
        sa.Column("confirmation_id", sa.UUID(), nullable=True),
        sa.Column("generation", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("payload_ciphertext", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), server_default="pending", nullable=False),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("lease_id", sa.UUID(), nullable=True),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.String(length=100), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(kind = 'campaign') = (campaign_id IS NOT NULL) AND "
            "(kind = 'confirmation') = (confirmation_id IS NOT NULL)",
            name=op.f("ck_newsletter_deliveries_source_pair"),
        ),
        sa.CheckConstraint(
            "(status = 'pending') = (payload_ciphertext IS NOT NULL)",
            name=op.f("ck_newsletter_deliveries_payload_pair"),
        ),
        sa.CheckConstraint(
            "(status = 'sent') = (delivered_at IS NOT NULL)",
            name=op.f("ck_newsletter_deliveries_delivery_pair"),
        ),
        sa.CheckConstraint(
            "kind IN ('confirmation','welcome','campaign')",
            name=op.f("ck_newsletter_deliveries_kind"),
        ),
        sa.CheckConstraint(
            "status IN ('pending','sent','discarded','failed')",
            name=op.f("ck_newsletter_deliveries_status"),
        ),
        sa.CheckConstraint(
            "(lease_id IS NULL) = (locked_until IS NULL)",
            name=op.f("ck_newsletter_deliveries_lease_pair"),
        ),
        sa.CheckConstraint(
            "attempts >= 0 AND generation >= 0", name=op.f("ck_newsletter_deliveries_attempts")
        ),
        sa.ForeignKeyConstraint(
            ["campaign_id"],
            ["newsletter_campaigns.id"],
            name=op.f("fk_newsletter_deliveries_campaign_id_newsletter_campaigns"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["confirmation_id"],
            ["newsletter_confirmations.id"],
            name=op.f("fk_newsletter_deliveries_confirmation_id_newsletter_confirmations"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["subscriber_id"],
            ["newsletter_subscribers.id"],
            name=op.f("fk_newsletter_deliveries_subscriber_id_newsletter_subscribers"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_newsletter_deliveries")),
        sa.UniqueConstraint(
            "campaign_id", "subscriber_id", "generation", name="uq_newsletter_deliveries_recipient"
        ),
    )
    op.create_index(
        "ix_newsletter_deliveries_confirmation",
        "newsletter_deliveries",
        ["confirmation_id"],
        unique=False,
    )
    op.create_index(
        "ix_newsletter_deliveries_ready",
        "newsletter_deliveries",
        ["status", "next_attempt_at", "locked_until", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_newsletter_deliveries_subscriber",
        "newsletter_deliveries",
        ["subscriber_id", "status"],
        unique=False,
    )
    op.create_table(
        "newsletter_articles",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("campaign_id", sa.UUID(), nullable=False),
        sa.Column("publication_id", sa.UUID(), nullable=False),
        sa.Column("source_revision", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("slug", sa.String(length=160), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("excerpt", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "position >= 0 AND position < 20 AND source_revision > 0",
            name=op.f("ck_newsletter_articles_position"),
        ),
        sa.ForeignKeyConstraint(
            ["campaign_id"],
            ["newsletter_campaigns.id"],
            name=op.f("fk_newsletter_articles_campaign_id_newsletter_campaigns"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["publication_id", "source_revision"],
            ["editorial_revisions.publication_id", "editorial_revisions.version"],
            name=op.f("fk_newsletter_articles_publication_id_editorial_revisions"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_newsletter_articles")),
        sa.UniqueConstraint("campaign_id", "position", name="uq_newsletter_articles_position"),
        sa.UniqueConstraint(
            "campaign_id", "publication_id", name="uq_newsletter_articles_publication"
        ),
    )
    op.create_index(
        "ix_newsletter_articles_source",
        "newsletter_articles",
        ["publication_id", "source_revision"],
        unique=False,
    )
    # ### end Alembic commands ###

    install_guards()


def downgrade() -> None:
    if op.get_bind().scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM newsletter_subscribers) "
            "OR EXISTS (SELECT 1 FROM newsletter_campaigns)"
        )
    ):
        raise RuntimeError(
            "Downgrade refused: newsletter consent and campaign history must be preserved."
        )
    # ### commands auto generated by Alembic - please adjust! ###
    op.drop_index("ix_newsletter_articles_source", table_name="newsletter_articles")
    op.drop_table("newsletter_articles")
    op.drop_index("ix_newsletter_deliveries_subscriber", table_name="newsletter_deliveries")
    op.drop_index("ix_newsletter_deliveries_ready", table_name="newsletter_deliveries")
    op.drop_index("ix_newsletter_deliveries_confirmation", table_name="newsletter_deliveries")
    op.drop_table("newsletter_deliveries")
    op.drop_index("ix_newsletter_campaign_events_actor", table_name="newsletter_campaign_events")
    op.drop_table("newsletter_campaign_events")
    op.drop_table("newsletter_subscriber_events")
    op.drop_index("ix_newsletter_confirmations_subscriber", table_name="newsletter_confirmations")
    op.drop_table("newsletter_confirmations")
    op.drop_index("ix_newsletter_campaigns_queue_actor", table_name="newsletter_campaigns")
    op.drop_index("ix_newsletter_campaigns_creator", table_name="newsletter_campaigns")
    op.drop_index("ix_newsletter_campaigns_created", table_name="newsletter_campaigns")
    op.drop_table("newsletter_campaigns")
    op.drop_index("ix_newsletter_subscribers_audience", table_name="newsletter_subscribers")
    op.drop_table("newsletter_subscribers")
    op.execute("DROP FUNCTION newsletter_guard_delivery()")
    op.execute("DROP FUNCTION newsletter_guard_article()")
    op.execute("DROP FUNCTION newsletter_guard_campaign()")
    op.execute("DROP FUNCTION newsletter_guard_subscriber()")
    # ### end Alembic commands ###
