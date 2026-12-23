import json
import os
import secrets
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from cryptography.fernet import Fernet
from pydantic import SecretStr
from sqlalchemy import Connection, select, text
from sqlalchemy.ext.asyncio import (
    AsyncConnection,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.schema import CreateSchema

from souplas.core.config import Settings, get_settings
from souplas.db.base import Base
from souplas.domains.auth.security import decrypt, token_hash, utcnow
from souplas.domains.auth.service import AuthService, Principal
from souplas.models.auth import AuthMail, AuthSession
from souplas.models.identity import Role, User, UserProfile, UserRole, UserStatus


@dataclass
class AuthDatabase:
    connection: AsyncConnection
    factory: async_sessionmaker[AsyncSession]
    settings: Settings

    async def grant_super_admin(self, user_id: uuid.UUID) -> None:
        role_id = await self.connection.scalar(select(Role.id).where(Role.code == "super_admin"))
        assert role_id is not None
        await self.connection.execute(
            UserRole.__table__.insert().values(user_id=user_id, role_id=role_id)
        )

    @asynccontextmanager
    async def service(self) -> AsyncIterator[AuthService]:
        async with self.factory() as session:
            yield AuthService(session, self.settings)

    async def latest_token(self) -> str:
        payload = await self.connection.scalar(
            select(AuthMail.payload_ciphertext).order_by(AuthMail.created_at.desc()).limit(1)
        )
        assert payload is not None
        body = json.loads(decrypt(self.settings, payload))["body"]
        return str(body.splitlines()[1].split("#token=", 1)[1])


@dataclass
class ReportingActor:
    principal: Principal
    token: str = field(repr=False)

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": "Bearer " + self.token}


@dataclass
class ReportingActors:
    reporter: ReportingActor
    other: ReportingActor
    editor: ReportingActor
    admin: ReportingActor
    reader: ReportingActor
    super_admin: ReportingActor


@pytest.fixture
async def reporting_actors(auth_db: AuthDatabase) -> ReportingActors:
    actors = []
    now = utcnow()
    for role in ("reporter", "reporter", "editor", "admin", "reader", "super_admin"):
        user_id, session_id = uuid.uuid4(), uuid.uuid4()
        token = secrets.token_urlsafe(32)
        await auth_db.connection.execute(
            User.__table__.insert().values(
                id=user_id,
                email=f"reporting-{user_id}@example.org",
                status=UserStatus.ACTIVE,
                email_verified_at=now,
            )
        )
        await auth_db.connection.execute(
            UserProfile.__table__.insert().values(
                user_id=user_id,
                display_name="Reporting test",
            )
        )
        role_id = await auth_db.connection.scalar(select(Role.id).where(Role.code == role))
        await auth_db.connection.execute(
            UserRole.__table__.insert().values(
                user_id=user_id,
                role_id=role_id,
            )
        )
        await auth_db.connection.execute(
            AuthSession.__table__.insert().values(
                id=session_id,
                user_id=user_id,
                family_id=uuid.uuid4(),
                access_hash=token_hash(token),
                refresh_hash=token_hash(secrets.token_urlsafe(32)),
                access_expires_at=now + timedelta(minutes=15),
                refresh_expires_at=now + timedelta(days=14),
                mfa_verified=True,
                created_at=now,
            )
        )
        actors.append(ReportingActor(Principal(user_id, session_id), token))
    return ReportingActors(*actors)


@pytest.fixture
async def auth_db(tmp_path: Path) -> AsyncIterator[AuthDatabase]:
    if os.environ.get("SOUPLAS_TEST_DATABASE") != "1":
        pytest.skip("Set SOUPLAS_TEST_DATABASE=1 to exercise authentication against PostgreSQL")
    base = get_settings()
    settings = base.model_copy(
        update={
            "auth_encryption_key": SecretStr(Fernet.generate_key().decode("ascii")),
            "smtp_host": None,
            "smtp_from": None,
            "smtp_password": None,
            "media_storage_path": tmp_path / "media",
        }
    )
    engine = create_async_engine(base.database_url.get_secret_value(), hide_parameters=True)
    try:
        async with engine.connect() as connection:
            transaction = await connection.begin()
            try:
                # Run the real Alembic migrations in a transaction-local schema,
                # so first-admin tests also work after a real admin has been created.
                schema = f"auth_test_{uuid.uuid4().hex}"
                await connection.execute(CreateSchema(schema))
                await connection.execute(text(f'SET LOCAL search_path TO "{schema}", public'))

                def migrate(sync_connection: Connection) -> None:
                    config = Config("alembic.ini")
                    config.attributes["connection"] = sync_connection
                    config.attributes["version_table_schema"] = schema
                    command.upgrade(config, "head")

                await connection.run_sync(migrate)
                # The version table must not fall back to public.alembic_version;
                # otherwise unqualified queries would accidentally test live tables.
                assert (
                    await connection.scalar(
                        text("SELECT count(*) FROM pg_tables WHERE schemaname = :schema"),
                        {"schema": schema},
                    )
                    == len(Base.metadata.tables) + 1
                )
                factory = async_sessionmaker(
                    connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
                )
                yield AuthDatabase(connection, factory, settings)
            finally:
                await transaction.rollback()
    finally:
        await engine.dispose()
