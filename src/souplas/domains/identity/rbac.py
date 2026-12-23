import uuid
from enum import StrEnum

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from souplas.models.identity import Permission, Role, RolePermission, User, UserRole, UserStatus


class PermissionCode(StrEnum):
    PROFILE_READ_OWN = "profile.read_own"
    PROFILE_UPDATE_OWN = "profile.update_own"
    USERS_READ = "users.read"
    USERS_ACTIVATE = "users.activate"
    ROLES_READ = "roles.read"
    ROLES_ASSIGN = "roles.assign"
    ROLES_REVOKE = "roles.revoke"
    PERMISSIONS_READ = "permissions.read"
    SUPER_ADMIN_MANAGE = "super_admin.manage"
    REPORTING_PROPOSE = "reporting.propose"
    REPORTING_READ_OWN = "reporting.read_own"
    REPORTING_WRITE_OWN = "reporting.write_own"
    REPORTING_READ_ALL = "reporting.read_all"
    REPORTING_MANAGE = "reporting.manage"
    REPORTING_REVIEW = "reporting.review"
    PUBLICATIONS_READ = "publications.read"
    PUBLICATIONS_WRITE = "publications.write"
    PUBLICATIONS_RESTORE = "publications.restore"
    PUBLICATIONS_SUBMIT = "publications.submit"
    PUBLICATIONS_REVIEW = "publications.review"
    PUBLICATIONS_PUBLISH = "publications.publish"
    PUBLICATIONS_REOPEN = "publications.reopen"
    PUBLICATIONS_WITHDRAW = "publications.withdraw"
    PUBLICATIONS_REQUEST_WITHDRAWAL = "publications.request_withdrawal"
    TRANSLATIONS_READ_ASSIGNED = "translations.read_assigned"
    TRANSLATIONS_WRITE_ASSIGNED = "translations.write_assigned"
    TRANSLATIONS_SUBMIT_ASSIGNED = "translations.submit_assigned"
    TRANSLATIONS_ASSIGN = "translations.assign"
    TRANSLATIONS_REVIEW = "translations.review"
    HOMEPAGE_MANAGE = "homepage.manage"
    MEDIA_UPLOAD = "media.upload"
    MEDIA_READ_OWN = "media.read_own"
    MEDIA_READ_ALL = "media.read_all"
    MEDIA_ARCHIVE = "media.archive"
    COMMENTS_CREATE = "comments.create"
    COMMENTS_READ_OWN = "comments.read_own"
    COMMENTS_UPDATE_OWN = "comments.update_own"
    COMMENTS_DELETE_OWN = "comments.delete_own"
    COMMENTS_REPORT = "comments.report"
    COMMENTS_READ_ALL = "comments.read_all"
    COMMENTS_MODERATE = "comments.moderate"
    PUBLICATIONS_LIKE = "publications.like"
    NEWSLETTER_READ = "newsletter.read"
    NEWSLETTER_WRITE = "newsletter.write"
    NEWSLETTER_SEND = "newsletter.send"
    NEWSLETTER_SUBSCRIBERS_READ = "newsletter.subscribers.read"
    ADVERTISING_READ = "advertising.read"
    ADVERTISING_WRITE = "advertising.write"
    ADVERTISING_MANAGE = "advertising.manage"
    ANALYTICS_READ = "analytics.read"
    AUDIT_READ = "audit.read"
    CONTACT_READ = "contact.read"
    CONTACT_MANAGE = "contact.manage"


class PermissionDenied(Exception):
    """The principal does not have the requested permission."""


class IdentityNotFound(Exception):
    """The target user or role does not exist."""


class RoleAlreadyAssigned(Exception):
    """The target user already has an active assignment of this role."""


class RoleAssignmentNotFound(Exception):
    """The target user does not have an active assignment of this role."""


async def get_permissions(session: AsyncSession, user_id: uuid.UUID) -> frozenset[str]:
    """Read explicit grants for an active principal; role priority grants no rights."""
    statement = (
        select(Permission.code)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .join(UserRole, UserRole.role_id == RolePermission.role_id)
        .join(User, User.id == UserRole.user_id)
        .where(
            User.id == user_id,
            User.status == UserStatus.ACTIVE,
            User.deleted_at.is_(None),
            UserRole.revoked_at.is_(None),
        )
        .distinct()
    )
    return frozenset(await session.scalars(statement))


async def has_permission(session: AsyncSession, user_id: uuid.UUID, permission: str) -> bool:
    return permission in await get_permissions(session, user_id)


async def require_permission(session: AsyncSession, user_id: uuid.UUID, permission: str) -> None:
    if not await has_permission(session, user_id, permission):
        raise PermissionDenied(permission)


async def _lock_target(
    session: AsyncSession, actor_id: uuid.UUID, user_id: uuid.UUID, role_code: str
) -> Role:
    # A stable lock order prevents reciprocal operations from deadlocking.
    # Locking the actor also serializes revocation of the actor's own grants.
    user_ids = set(
        await session.scalars(
            select(User.id)
            .where(User.id.in_((actor_id, user_id)))
            .order_by(User.id)
            .with_for_update()
        )
    )
    role_query = select(Role).where(Role.code == role_code)
    if role_code == "super_admin":
        role_query = role_query.with_for_update()
    role = await session.scalar(role_query)
    if user_id not in user_ids or role is None:
        raise IdentityNotFound()
    return role


async def assign_role(
    session: AsyncSession, *, actor_id: uuid.UUID, user_id: uuid.UUID, role_code: str
) -> UserRole:
    """Commit a standalone transaction or use a savepoint in a caller-owned transaction."""
    async with session.begin_nested() if session.in_transaction() else session.begin():
        await require_permission(session, actor_id, PermissionCode.ROLES_ASSIGN)
        role = await _lock_target(session, actor_id, user_id, role_code)
        await require_permission(session, actor_id, PermissionCode.ROLES_ASSIGN)
        if role_code == "super_admin":
            await require_permission(session, actor_id, PermissionCode.SUPER_ADMIN_MANAGE)
        existing = await session.scalar(
            select(UserRole).where(
                UserRole.user_id == user_id,
                UserRole.role_id == role.id,
                UserRole.revoked_at.is_(None),
            )
        )
        if existing is not None:
            raise RoleAlreadyAssigned()
        assignment = UserRole(user_id=user_id, role_id=role.id, assigned_by=actor_id)
        session.add(assignment)
        await session.flush()
        return assignment


async def revoke_role(
    session: AsyncSession, *, actor_id: uuid.UUID, user_id: uuid.UUID, role_code: str
) -> UserRole:
    """Revoke an assignment without deleting its history, in a single transaction."""
    async with session.begin_nested() if session.in_transaction() else session.begin():
        await require_permission(session, actor_id, PermissionCode.ROLES_REVOKE)
        role = await _lock_target(session, actor_id, user_id, role_code)
        await require_permission(session, actor_id, PermissionCode.ROLES_REVOKE)
        if role_code == "super_admin":
            await require_permission(session, actor_id, PermissionCode.SUPER_ADMIN_MANAGE)
        assignment = await session.scalar(
            select(UserRole).where(
                UserRole.user_id == user_id,
                UserRole.role_id == role.id,
                UserRole.revoked_at.is_(None),
            )
        )
        if assignment is None:
            raise RoleAssignmentNotFound()
        if role_code == "super_admin":
            another_active_holder = await session.scalar(
                select(UserRole.id)
                .join(User, User.id == UserRole.user_id)
                .where(
                    UserRole.role_id == role.id,
                    UserRole.id != assignment.id,
                    UserRole.revoked_at.is_(None),
                    User.status == UserStatus.ACTIVE,
                    User.deleted_at.is_(None),
                )
                .limit(1)
            )
            if another_active_holder is None:
                raise PermissionDenied("last_super_admin")
        assignment.revoked_at = await session.scalar(select(func.now()))
        assignment.revoked_by = actor_id
        await session.flush()
        return assignment
