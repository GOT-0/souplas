"""Opt-in checks against the migrated project database, with rolled-back writes."""

import os
import uuid
from collections.abc import AsyncIterator

import pytest
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Connection, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from souplas.core.config import get_settings
from souplas.db.base import Base
from souplas.models.identity import Role, User, UserProfile, UserRole

pytestmark = pytest.mark.skipif(
    os.environ.get("SOUPLAS_TEST_DATABASE") != "1",
    reason="Set SOUPLAS_TEST_DATABASE=1 to check the migrated project PostgreSQL database",
)


@pytest.fixture
async def connection() -> AsyncIterator[AsyncConnection]:
    engine = create_async_engine(get_settings().database_url.get_secret_value())
    try:
        async with engine.connect() as connection:
            transaction = await connection.begin()
            try:
                yield connection
            finally:
                await transaction.rollback()
    finally:
        await engine.dispose()


async def test_migrated_schema_matches_models(connection: AsyncConnection) -> None:
    def check_schema(sync_connection: Connection) -> None:
        context = MigrationContext.configure(
            sync_connection, opts={"compare_type": True, "compare_server_default": True}
        )
        assert context.get_current_revision() == ScriptDirectory.from_config(
            Config("alembic.ini")
        ).get_current_head()
        assert set(inspect(sync_connection).get_table_names()) == {
            *Base.metadata.tables,
            "alembic_version",
        }
        assert compare_metadata(context, Base.metadata) == []

    await connection.run_sync(check_schema)


async def test_email_uniqueness_is_case_insensitive(connection: AsyncConnection) -> None:
    email = f"migration-{uuid.uuid4()}@example.invalid"
    await connection.execute(User.__table__.insert().values(email=email))
    with pytest.raises(IntegrityError):
        async with connection.begin_nested():
            await connection.execute(User.__table__.insert().values(email=email.upper()))


async def test_profile_requires_existing_user(connection: AsyncConnection) -> None:
    with pytest.raises(IntegrityError):
        async with connection.begin_nested():
            await connection.execute(
                UserProfile.__table__.insert().values(user_id=uuid.uuid4(), display_name="Check")
            )


async def test_active_role_uniqueness_preserves_history(connection: AsyncConnection) -> None:
    user_id, role_id = uuid.uuid4(), uuid.uuid4()
    await connection.execute(
        User.__table__.insert().values(id=user_id, email=f"migration-{user_id}@example.invalid")
    )
    await connection.execute(
        Role.__table__.insert().values(id=role_id, code=str(role_id), name="Check", priority=1)
    )
    assignment = {"user_id": user_id, "role_id": role_id}
    await connection.execute(UserRole.__table__.insert().values(**assignment))
    with pytest.raises(IntegrityError):
        async with connection.begin_nested():
            await connection.execute(UserRole.__table__.insert().values(**assignment))
    await connection.execute(
        UserRole.__table__.update()
        .where(UserRole.user_id == user_id, UserRole.role_id == role_id)
        .values(revoked_at=text("now()"))
    )
    await connection.execute(UserRole.__table__.insert().values(**assignment))
    assert (
        await connection.scalar(
            text("SELECT count(*) FROM user_roles WHERE user_id = :user_id"), {"user_id": user_id}
        )
        == 2
    )
