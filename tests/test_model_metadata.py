from souplas import models  # noqa: F401
from souplas.db.base import Base


def test_identity_tables_are_registered() -> None:
    expected_tables = {
        "permissions",
        "role_permissions",
        "roles",
        "user_profiles",
        "user_roles",
        "users",
    }

    assert expected_tables.issubset(Base.metadata.tables)
