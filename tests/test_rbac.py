import os
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import UTC, datetime

import pytest
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import Connection, func, select
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession, create_async_engine

from souplas.core.config import get_settings
from souplas.domains.identity.rbac import (
    IdentityNotFound,
    PermissionCode,
    PermissionDenied,
    RoleAlreadyAssigned,
    RoleAssignmentNotFound,
    assign_role,
    get_permissions,
    has_permission,
    require_permission,
    revoke_role,
)
from souplas.models.identity import Permission, Role, RolePermission, User, UserRole, UserStatus

pytestmark = pytest.mark.skipif(
    os.environ.get("SOUPLAS_TEST_DATABASE") != "1",
    reason="Set SOUPLAS_TEST_DATABASE=1 to exercise RBAC against PostgreSQL",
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


def new_session(connection: AsyncConnection) -> AsyncSession:
    return AsyncSession(
        connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
    )


async def make_user(
    connection: AsyncConnection,
    roles: tuple[str, ...] = (),
    status: UserStatus = UserStatus.ACTIVE,
    deleted: bool = False,
) -> uuid.UUID:
    user_id = uuid.uuid4()
    await connection.execute(
        User.__table__.insert().values(
            id=user_id,
            email=f"rbac-{user_id}@example.invalid",
            status=status,
            deleted_at=datetime.now(UTC) if deleted else None,
        )
    )
    for code in roles:
        role_id = await connection.scalar(select(Role.id).where(Role.code == code))
        assert role_id is not None
        await connection.execute(
            UserRole.__table__.insert().values(user_id=user_id, role_id=role_id)
        )
    return user_id


async def test_catalog_and_explicit_admin_grants(connection: AsyncConnection) -> None:
    codes = set(await connection.scalars(select(Role.code)))
    assert {"reader", "reporter", "editor", "admin", "super_admin"} <= codes
    assert set(PermissionCode) <= set(await connection.scalars(select(Permission.code)))
    admin_id = await make_user(connection, ("admin",))
    async with new_session(connection) as session:
        assert await get_permissions(session, admin_id) == set(PermissionCode) - {
            PermissionCode.SUPER_ADMIN_MANAGE,
            PermissionCode.PUBLICATIONS_PUBLISH,
            PermissionCode.PUBLICATIONS_WITHDRAW,
        }
    super_id = await make_user(connection, ("super_admin",))
    async with new_session(connection) as session:
        assert await get_permissions(session, super_id) == frozenset(PermissionCode)


async def test_super_admin_grants_require_special_permission_and_preserve_last_holder(
    connection: AsyncConnection,
) -> None:
    existing_holders = await connection.scalar(
        select(func.count())
        .select_from(UserRole)
        .join(Role, UserRole.role_id == Role.id)
        .join(User, UserRole.user_id == User.id)
        .where(
            Role.code == "super_admin",
            User.status == UserStatus.ACTIVE,
            User.deleted_at.is_(None),
        )
    )
    admin_id = await make_user(connection, ("admin",))
    super_id = await make_user(connection, ("super_admin",))
    target_id = await make_user(connection)
    async with new_session(connection) as session:
        with pytest.raises(PermissionDenied):
            await assign_role(
                session, actor_id=admin_id, user_id=target_id, role_code="super_admin"
            )
        await assign_role(session, actor_id=super_id, user_id=target_id, role_code="super_admin")
        with pytest.raises(PermissionDenied):
            await revoke_role(
                session, actor_id=admin_id, user_id=target_id, role_code="super_admin"
            )
        await revoke_role(session, actor_id=super_id, user_id=target_id, role_code="super_admin")
        if not existing_holders:
            with pytest.raises(PermissionDenied, match="last_super_admin"):
                await revoke_role(
                    session, actor_id=super_id, user_id=super_id, role_code="super_admin"
                )
    disabled_id = await make_user(connection, ("super_admin",), status=UserStatus.DISABLED)
    async with new_session(connection) as session:
        await revoke_role(session, actor_id=super_id, user_id=disabled_id, role_code="super_admin")
        if existing_holders:
            await revoke_role(session, actor_id=super_id, user_id=super_id, role_code="super_admin")
        else:
            with pytest.raises(PermissionDenied, match="last_super_admin"):
                await revoke_role(
                    session, actor_id=super_id, user_id=super_id, role_code="super_admin"
                )


@pytest.mark.parametrize("role", ["reader", "reporter", "editor", "translator"])
async def test_baseline_roles_cannot_manage_roles(connection: AsyncConnection, role: str) -> None:
    user_id = await make_user(connection, (role,))
    async with new_session(connection) as session:
        reporting = {
            "reader": set(),
            "reporter": {
                PermissionCode.REPORTING_PROPOSE,
                PermissionCode.REPORTING_READ_OWN,
                PermissionCode.REPORTING_WRITE_OWN,
                PermissionCode.MEDIA_UPLOAD,
                PermissionCode.MEDIA_READ_OWN,
            },
            "translator": {
                PermissionCode.TRANSLATIONS_READ_ASSIGNED,
                PermissionCode.TRANSLATIONS_WRITE_ASSIGNED,
                PermissionCode.TRANSLATIONS_SUBMIT_ASSIGNED,
            },
            "editor": {
                PermissionCode.ADVERTISING_READ,
                PermissionCode.ADVERTISING_WRITE,
                PermissionCode.ANALYTICS_READ,
                PermissionCode.NEWSLETTER_READ,
                PermissionCode.NEWSLETTER_WRITE,
                PermissionCode.COMMENTS_READ_ALL,
                PermissionCode.COMMENTS_MODERATE,
                PermissionCode.REPORTING_READ_ALL,
                PermissionCode.REPORTING_MANAGE,
                PermissionCode.REPORTING_REVIEW,
                PermissionCode.PUBLICATIONS_READ,
                PermissionCode.PUBLICATIONS_WRITE,
                PermissionCode.PUBLICATIONS_RESTORE,
                PermissionCode.PUBLICATIONS_SUBMIT,
                PermissionCode.PUBLICATIONS_REOPEN,
                PermissionCode.TRANSLATIONS_READ_ASSIGNED,
                PermissionCode.TRANSLATIONS_WRITE_ASSIGNED,
                PermissionCode.TRANSLATIONS_SUBMIT_ASSIGNED,
                PermissionCode.MEDIA_UPLOAD,
                PermissionCode.MEDIA_READ_OWN,
                PermissionCode.MEDIA_READ_ALL,
            },
        }
        reader_permissions = (
            {
                PermissionCode.PROFILE_READ_OWN,
                PermissionCode.PROFILE_UPDATE_OWN,
                PermissionCode.COMMENTS_CREATE,
                PermissionCode.COMMENTS_READ_OWN,
                PermissionCode.COMMENTS_UPDATE_OWN,
                PermissionCode.COMMENTS_DELETE_OWN,
                PermissionCode.COMMENTS_REPORT,
                PermissionCode.PUBLICATIONS_LIKE,
            }
            if role != "translator"
            else set()
        )
        assert await get_permissions(session, user_id) == reader_permissions | reporting[role]
        with pytest.raises(PermissionDenied):
            await require_permission(session, user_id, PermissionCode.ROLES_ASSIGN)


@pytest.mark.parametrize("status", [s for s in UserStatus if s != UserStatus.ACTIVE])
async def test_inactive_admin_denied(connection: AsyncConnection, status: UserStatus) -> None:
    user_id = await make_user(connection, ("admin",), status=status)
    async with new_session(connection) as session:
        assert await get_permissions(session, user_id) == frozenset()


async def test_soft_deleted_admin_denied(connection: AsyncConnection) -> None:
    user_id = await make_user(connection, ("admin",), deleted=True)
    async with new_session(connection) as session:
        assert not await has_permission(session, user_id, PermissionCode.ROLES_ASSIGN)


async def test_missing_user_and_unknown_permission_denied(connection: AsyncConnection) -> None:
    user_id = await make_user(connection, ("admin",))
    async with new_session(connection) as session:
        assert await get_permissions(session, uuid.uuid4()) == frozenset()
        assert not await has_permission(session, user_id, "unknown.permission")
        with pytest.raises(PermissionDenied):
            await require_permission(session, uuid.uuid4(), PermissionCode.PROFILE_READ_OWN)


async def test_union_of_roles_and_priority_grants_no_access(connection: AsyncConnection) -> None:
    user_id = await make_user(connection, ("reader", "editor"))
    role_id = uuid.uuid4()
    await connection.execute(
        Role.__table__.insert().values(
            id=role_id, code=str(role_id), name="High priority", priority=1000, is_system=False
        )
    )
    await connection.execute(UserRole.__table__.insert().values(user_id=user_id, role_id=role_id))
    editor_id = await connection.scalar(select(Role.id).where(Role.code == "editor"))
    permission_id = await connection.scalar(
        select(Permission.id).where(Permission.code == PermissionCode.USERS_READ)
    )
    await connection.execute(
        RolePermission.__table__.insert().values(role_id=editor_id, permission_id=permission_id)
    )
    async with new_session(connection) as session:
        assert await get_permissions(session, user_id) == {
            PermissionCode.PROFILE_READ_OWN,
            PermissionCode.PROFILE_UPDATE_OWN,
            PermissionCode.USERS_READ,
            PermissionCode.ADVERTISING_READ,
            PermissionCode.ADVERTISING_WRITE,
            PermissionCode.ANALYTICS_READ,
            PermissionCode.NEWSLETTER_READ,
            PermissionCode.NEWSLETTER_WRITE,
            PermissionCode.COMMENTS_CREATE,
            PermissionCode.COMMENTS_READ_OWN,
            PermissionCode.COMMENTS_UPDATE_OWN,
            PermissionCode.COMMENTS_DELETE_OWN,
            PermissionCode.COMMENTS_REPORT,
            PermissionCode.PUBLICATIONS_LIKE,
            PermissionCode.COMMENTS_READ_ALL,
            PermissionCode.COMMENTS_MODERATE,
            PermissionCode.REPORTING_READ_ALL,
            PermissionCode.REPORTING_MANAGE,
            PermissionCode.REPORTING_REVIEW,
            PermissionCode.PUBLICATIONS_READ,
            PermissionCode.PUBLICATIONS_WRITE,
            PermissionCode.PUBLICATIONS_RESTORE,
            PermissionCode.PUBLICATIONS_SUBMIT,
            PermissionCode.PUBLICATIONS_REOPEN,
            PermissionCode.TRANSLATIONS_READ_ASSIGNED,
            PermissionCode.TRANSLATIONS_WRITE_ASSIGNED,
            PermissionCode.TRANSLATIONS_SUBMIT_ASSIGNED,
            PermissionCode.MEDIA_UPLOAD,
            PermissionCode.MEDIA_READ_OWN,
            PermissionCode.MEDIA_READ_ALL,
        }
        assert not await has_permission(session, user_id, PermissionCode.ROLES_ASSIGN)


async def test_assign_revoke_and_reassign_preserves_attribution(
    connection: AsyncConnection,
) -> None:
    actor_id = await make_user(connection, ("admin",))
    user_id = await make_user(connection)
    async with new_session(connection) as session:
        first = await assign_role(session, actor_id=actor_id, user_id=user_id, role_code="reader")
        assert first.assigned_by == actor_id
        assert first.assigned_at is not None
        with pytest.raises(RoleAlreadyAssigned):
            await assign_role(session, actor_id=actor_id, user_id=user_id, role_code="reader")
        revoked = await revoke_role(session, actor_id=actor_id, user_id=user_id, role_code="reader")
        assert revoked.id == first.id
        assert revoked.revoked_by == actor_id
        assert revoked.revoked_at is not None
    async with new_session(connection) as session:
        assert await get_permissions(session, user_id) == frozenset()
    async with new_session(connection) as session:
        second = await assign_role(session, actor_id=actor_id, user_id=user_id, role_code="reader")
        assert second.id != first.id
    assignments = (
        (await connection.execute(select(UserRole.__table__).where(UserRole.user_id == user_id)))
        .mappings()
        .all()
    )
    assert len(assignments) == 2
    assert sum(row["revoked_at"] is None for row in assignments) == 1


@pytest.mark.parametrize("operation", [assign_role, revoke_role])
async def test_role_changes_require_permission(
    connection: AsyncConnection, operation: Callable[..., Awaitable[UserRole]]
) -> None:
    actor_id = await make_user(connection, ("reader",))
    target_id = await make_user(connection, ("reader",))
    async with new_session(connection) as session:
        with pytest.raises(PermissionDenied):
            await operation(session, actor_id=actor_id, user_id=target_id, role_code="admin")
    assert (
        await connection.scalar(
            select(func.count())
            .select_from(UserRole)
            .where(UserRole.user_id == target_id, UserRole.revoked_at.is_(None))
        )
        == 1
    )


@pytest.mark.parametrize("missing_target", [True, False])
async def test_assignment_rejects_missing_target_or_role(
    connection: AsyncConnection, missing_target: bool
) -> None:
    actor_id = await make_user(connection, ("admin",))
    target_id = uuid.uuid4() if missing_target else await make_user(connection)
    async with new_session(connection) as session:
        with pytest.raises(IdentityNotFound):
            await assign_role(
                session,
                actor_id=actor_id,
                user_id=target_id,
                role_code="reader" if missing_target else "missing-role",
            )


async def test_revoking_missing_assignment_rejected(connection: AsyncConnection) -> None:
    actor_id = await make_user(connection, ("admin",))
    target_id = await make_user(connection)
    async with new_session(connection) as session:
        with pytest.raises(RoleAssignmentNotFound):
            await revoke_role(session, actor_id=actor_id, user_id=target_id, role_code="reader")


async def test_failure_after_insert_rolls_back_assignment(
    connection: AsyncConnection, monkeypatch: pytest.MonkeyPatch
) -> None:
    actor_id = await make_user(connection, ("admin",))
    target_id = await make_user(connection)
    async with new_session(connection) as session:
        original_flush = session.flush

        async def fail_after_flush() -> None:
            await original_flush()
            raise RuntimeError("Simulated failure after database insertion")

        monkeypatch.setattr(session, "flush", fail_after_flush)
        with pytest.raises(RuntimeError, match="Simulated failure"):
            await assign_role(session, actor_id=actor_id, user_id=target_id, role_code="reader")
    assert (
        await connection.scalar(
            select(func.count()).select_from(UserRole).where(UserRole.user_id == target_id)
        )
        == 0
    )


async def test_catalog_reapplication_preserves_existing_data(connection: AsyncConnection) -> None:
    await connection.execute(
        Role.__table__.update().where(Role.code == "reader").values(name="Custom")
    )
    permission_id = await connection.scalar(
        select(Permission.id).where(Permission.code == "users.read")
    )
    role_id = await connection.scalar(select(Role.id).where(Role.code == "reader"))
    await connection.execute(
        RolePermission.__table__.insert().values(role_id=role_id, permission_id=permission_id)
    )
    before = await connection.scalar(select(func.count()).select_from(RolePermission))

    def repeat_upgrade(sync_connection: Connection) -> None:
        migration = ScriptDirectory.from_config(Config("alembic.ini")).get_revision(
            "0002_rbac_catalog"
        )
        assert migration is not None
        with Operations.context(MigrationContext.configure(sync_connection)):
            migration.module.upgrade()
            migration.module.upgrade()

    await connection.run_sync(repeat_upgrade)
    assert await connection.scalar(select(Role.name).where(Role.code == "reader")) == "Custom"
    assert await connection.scalar(select(func.count()).select_from(RolePermission)) == before
