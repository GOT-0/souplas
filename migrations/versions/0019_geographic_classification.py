"""Separate editorial rubrics from geography without guessing legacy locations."""

import json
from collections.abc import Sequence
from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision: str = "0019_geographic_classification"
down_revision: str | None = "0018_immediate_comments"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DEPARTMENTS = (
    ("HT-AR", "Artibonite"),
    ("HT-CE", "Centre"),
    ("HT-GA", "Grande-Anse"),
    ("HT-NI", "Nippes"),
    ("HT-ND", "Nord"),
    ("HT-NE", "Nord-Est"),
    ("HT-NO", "Nord-Ouest"),
    ("HT-OU", "Ouest"),
    ("HT-SD", "Sud"),
    ("HT-SE", "Sud-Est"),
)

SCOPE_CONSTRAINT = """
COALESCE(CASE
    WHEN geographic_scope IS NULL THEN
        category IS NULL AND country_code IS NULL
        AND department_code IS NULL AND locality IS NULL
        AND cardinality(topics) = 0
    WHEN geographic_scope = 'regional' THEN
        country_code = 'HT'
        AND (department_code IS NOT NULL OR geography_needs_review)
        AND (category IS NOT NULL OR geography_needs_review)
    WHEN geographic_scope = 'national' THEN
        country_code = 'HT' AND department_code IS NULL AND locality IS NULL
        AND (category IS NOT NULL OR geography_needs_review)
    WHEN geographic_scope = 'international' THEN
        country_code IS NOT NULL AND country_code <> 'HT'
        AND department_code IS NULL AND category IS NOT NULL
    ELSE false
END, false)
"""

CATEGORY_CONSTRAINT = """
category IS NULL OR category IN (
    'editorial','economie','sport','societe','culture','politique',
    'geopolitique','education','sante','environnement',
    'technologie-numerique','justice-securite','sciences-recherche',
    'faits-marquants'
)
"""

TOPICS_CONSTRAINT = """
topics <@ ARRAY[
    'editorial','economie','sport','societe','culture','politique',
    'geopolitique','education','sante','environnement',
    'technologie-numerique','justice-securite','sciences-recherche',
    'faits-marquants','initiatives-citoyennes'
]::varchar[]
"""

PREVIOUS_SCOPE_CONSTRAINT = """
(geographic_scope IS NULL AND category IS NULL) OR
(geographic_scope = 'regional' AND category IS NOT NULL AND category IN
    ('vie-locale', 'economie', 'societe', 'culture', 'sport', 'institutions')) OR
(geographic_scope = 'national' AND category IS NOT NULL AND category IN
    ('politique', 'economie', 'societe', 'editorial', 'geopolitique',
     'technologie-numerique', 'justice-securite', 'sciences-recherche'))
"""

PREVIOUS_TOPICS_CONSTRAINT = """
topics <@ ARRAY[
    'environnement', 'sante', 'education',
    'initiatives-citoyennes', 'faits-marquants'
]::varchar[] AND
(geographic_scope IS NOT NULL OR cardinality(topics) = 0) AND
(geographic_scope = 'national' OR NOT ('faits-marquants' = ANY(topics)))
"""


def upgrade() -> None:
    countries = op.create_table(
        "geo_countries",
        sa.Column("code", sa.String(2), primary_key=True),
        sa.Column("alpha3", sa.String(3), nullable=False, unique=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("continent", sa.String(20), nullable=False),
    )
    departments = op.create_table(
        "geo_haiti_departments",
        sa.Column("code", sa.String(5), primary_key=True),
        sa.Column("name", sa.String(50), nullable=False),
    )
    catalogue = Path(__file__).resolve().parents[2] / "src/souplas/data/countries.json"
    op.bulk_insert(countries, json.loads(catalogue.read_text(encoding="utf-8")))
    op.bulk_insert(departments, [{"code": code, "name": name} for code, name in DEPARTMENTS])
    op.alter_column(
        "editorial_publications",
        "geographic_scope",
        type_=sa.String(15),
        existing_type=sa.String(10),
    )
    op.add_column("editorial_publications", sa.Column("country_code", sa.String(2), nullable=True))
    op.add_column(
        "editorial_publications", sa.Column("department_code", sa.String(5), nullable=True)
    )
    op.add_column("editorial_publications", sa.Column("locality", sa.String(120), nullable=True))
    op.add_column(
        "editorial_publications", sa.Column("legacy_category", sa.String(40), nullable=True)
    )
    op.add_column(
        "editorial_publications",
        sa.Column(
            "geography_needs_review", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
    )
    op.create_foreign_key(
        "fk_editorial_country",
        "editorial_publications",
        "geo_countries",
        ["country_code"],
        ["code"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_editorial_department",
        "editorial_publications",
        "geo_haiti_departments",
        ["department_code"],
        ["code"],
        ondelete="RESTRICT",
    )
    op.drop_constraint(
        op.f("ck_editorial_publications_taxonomy_scope_category"),
        "editorial_publications",
        type_="check",
    )
    op.drop_constraint(
        op.f("ck_editorial_publications_taxonomy_topics"), "editorial_publications", type_="check"
    )
    op.execute(
        "UPDATE editorial_publications SET country_code = 'HT' "
        "WHERE geographic_scope IN ('regional','national')"
    )
    op.execute(
        "UPDATE editorial_publications SET geography_needs_review = true "
        "WHERE geographic_scope = 'regional'"
    )
    op.execute(
        "UPDATE editorial_publications SET legacy_category = category, category = NULL, "
        "geography_needs_review = true WHERE category IN ('vie-locale','institutions')"
    )
    op.create_check_constraint(
        "taxonomy_scope_category",
        "editorial_publications",
        SCOPE_CONSTRAINT,
    )
    op.create_check_constraint(
        "taxonomy_category",
        "editorial_publications",
        CATEGORY_CONSTRAINT,
    )
    op.create_check_constraint(
        "taxonomy_topics",
        "editorial_publications",
        TOPICS_CONSTRAINT,
    )
    op.create_index(
        "ix_editorial_publications_geo",
        "editorial_publications",
        ["geographic_scope", "department_code", "country_code", "category"],
    )


def downgrade() -> None:
    connection = op.get_bind()
    if connection.scalar(
        sa.text(
            """SELECT 1 FROM editorial_publications
            WHERE geographic_scope = 'international'
               OR department_code IS NOT NULL OR locality IS NOT NULL
               OR COALESCE(CASE
                   WHEN geographic_scope IS NULL THEN category IS NULL
                   WHEN geographic_scope = 'regional' THEN
                       COALESCE(legacy_category, category) IN
                       ('vie-locale','economie','societe','culture','sport','institutions')
                   WHEN geographic_scope = 'national' THEN
                       COALESCE(legacy_category, category) IN
                       ('politique','economie','societe','editorial','geopolitique',
                        'technologie-numerique','justice-securite','sciences-recherche')
                   ELSE false END, false) IS NOT TRUE
               OR NOT (topics <@ ARRAY[
                   'environnement','sante','education',
                   'initiatives-citoyennes','faits-marquants']::varchar[])
               OR (geographic_scope = 'national' OR
                   NOT ('faits-marquants' = ANY(topics))) IS NOT TRUE
            LIMIT 1"""
        )
    ):
        raise RuntimeError("Cannot downgrade after new geographic classifications have been used.")
    if connection.scalar(
        sa.text(
            """SELECT 1 FROM editorial_revisions
            WHERE snapshot ? 'department_code' OR snapshot ? 'country_code'
               OR snapshot->>'geographic_scope' = 'international'
            LIMIT 1"""
        )
    ):
        raise RuntimeError("Cannot downgrade after new geographic revisions have been saved.")
    op.drop_index("ix_editorial_publications_geo", table_name="editorial_publications")
    op.drop_constraint(
        op.f("ck_editorial_publications_taxonomy_topics"), "editorial_publications", type_="check"
    )
    op.drop_constraint(
        op.f("ck_editorial_publications_taxonomy_category"), "editorial_publications", type_="check"
    )
    op.drop_constraint(
        op.f("ck_editorial_publications_taxonomy_scope_category"),
        "editorial_publications",
        type_="check",
    )
    op.execute(
        "UPDATE editorial_publications SET category = legacy_category "
        "WHERE legacy_category IS NOT NULL"
    )
    op.create_check_constraint(
        "taxonomy_scope_category", "editorial_publications", PREVIOUS_SCOPE_CONSTRAINT
    )
    op.create_check_constraint(
        "taxonomy_topics", "editorial_publications", PREVIOUS_TOPICS_CONSTRAINT
    )
    op.drop_constraint("fk_editorial_department", "editorial_publications", type_="foreignkey")
    op.drop_constraint("fk_editorial_country", "editorial_publications", type_="foreignkey")
    for name in (
        "geography_needs_review",
        "legacy_category",
        "locality",
        "department_code",
        "country_code",
    ):
        op.drop_column("editorial_publications", name)
    op.alter_column(
        "editorial_publications",
        "geographic_scope",
        type_=sa.String(10),
        existing_type=sa.String(15),
    )
    op.drop_table("geo_haiti_departments")
    op.drop_table("geo_countries")
