"""Keep the migration graph deployable from a fresh database."""

from alembic.config import Config
from alembic.script import ScriptDirectory


def test_migrations_have_one_head_and_public_rubrics_follow_taxonomy() -> None:
    scripts = ScriptDirectory.from_config(Config("alembic.ini"))

    assert scripts.get_heads() == ["0019_geographic_classification"]
    rubric = scripts.get_revision("0013_public_rubric_categories")
    assert rubric is not None
    assert rubric.down_revision == "0013_publication_taxonomy"
