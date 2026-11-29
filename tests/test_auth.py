import json
import uuid
from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import pyotp
import pytest
from sqlalchemy import func, select, update

from conftest import AuthDatabase
from souplas.domains.auth.errors import (
    AuthConfigurationError,
    AuthError,
    BootstrapRefused,
    InvalidActionToken,
    MFAAlreadyConfigured,
    RateLimited,
    SuperAdminBootstrapRefused,
)
from souplas.domains.auth.security import decrypt, token_hash, utcnow, verify_password
from souplas.domains.auth.service import Principal
from souplas.domains.identity.rbac import PermissionCode, PermissionDenied
from souplas.models.auth import (
    AuthActionToken,
    AuthEvent,
    AuthMail,
    AuthMFA,
    AuthSession,
    MFARecoveryCode,
)
from souplas.models.identity import Role, User, UserProfile, UserRole, UserStatus

PASSWORD = "Example password for tests 1234"


async def registered(db: AuthDatabase) -> tuple[str, uuid.UUID]:
    email = f"auth-{uuid.uuid4()}@example.org"
    async with db.service() as service:
        await service.register(email, PASSWORD, "Example")
    user_id = await db.connection.scalar(select(User.id).where(User.email == email))
    assert user_id is not None
    return email, user_id


async def active(db: AuthDatabase) -> tuple[str, uuid.UUID]:
    email, user_id = await registered(db)
    token = await db.latest_token()
    async with db.service() as service:
        await service.verify_email(token)
    return email, user_id


async def enroll_admin(db: AuthDatabase) -> tuple[str, Principal, list[str]]:
    email = f"admin-{uuid.uuid4()}@example.org"
    async with db.service() as service:
        await service.bootstrap_admin(email, PASSWORD, "Operator")
        tokens = await service.login(email, PASSWORD)
        assert not tokens.mfa_required
        principal = await service.authenticate(tokens.access_token)
        uri = await service.start_mfa(principal, PASSWORD)
        secret = parse_qs(urlparse(uri).query)["secret"][0]
        codes = await service.confirm_mfa(principal, pyotp.TOTP(secret).now())
    return email, principal, codes


async def test_registration_active_profile_reader_hash_and_encrypted_mail(
    auth_db: AuthDatabase,
) -> None:
    email, user_id = await registered(auth_db)
    row = (
        (await auth_db.connection.execute(select(User.__table__).where(User.id == user_id)))
        .mappings()
        .one()
    )
    assert row["status"] == UserStatus.ACTIVE
    assert row["password_hash"] != PASSWORD
    assert await verify_password(PASSWORD, row["password_hash"])
    assert (
        await auth_db.connection.scalar(
            select(UserProfile.display_name).where(UserProfile.user_id == user_id)
        )
        == "Example"
    )
    roles = await auth_db.connection.scalars(
        select(Role.code).join(UserRole).where(UserRole.user_id == user_id)
    )
    assert list(roles) == ["reader"]
    token = await auth_db.latest_token()
    action_hash = await auth_db.connection.scalar(
        select(AuthActionToken.token_hash).where(AuthActionToken.user_id == user_id)
    )
    assert action_hash == token_hash(token)
    payload = await auth_db.connection.scalar(select(AuthMail.payload_ciphertext))
    assert token not in payload and email not in payload
    async with auth_db.service() as service:
        pair = await service.login(email, PASSWORD)
        assert not pair.mfa_required
        principal = await service.authenticate(pair.access_token)
        assert (await service.me(principal)).email_verified is False


async def test_duplicate_registration_preserves_credentials(auth_db: AuthDatabase) -> None:
    email, user_id = await registered(auth_db)
    async with auth_db.service() as service:
        await service.register(email.upper(), "Different password 12345", "Other")
    assert await auth_db.connection.scalar(select(func.count()).select_from(User)) == 1
    hashed = await auth_db.connection.scalar(select(User.password_hash).where(User.id == user_id))
    assert await verify_password(PASSWORD, hashed)
    assert await auth_db.connection.scalar(select(func.count()).select_from(AuthMail)) == 1


async def test_registration_mail_link_keeps_safe_article_return(auth_db: AuthDatabase) -> None:
    async with auth_db.service() as service:
        await service.register(
            "link-reader@example.org", PASSWORD, "Link Reader", "/fr/articles/un-article"
        )
    token = await auth_db.latest_token()
    payload = await auth_db.connection.scalar(select(AuthMail.payload_ciphertext))
    message = json.loads(decrypt(auth_db.settings, payload))
    assert "/compte/verification?next=%2Ffr%2Farticles%2Fun-article#token=" in message["body"]
    assert token in message["body"]
    assert token not in payload


async def test_verification_single_use_and_activation(auth_db: AuthDatabase) -> None:
    _, user_id = await registered(auth_db)
    token = await auth_db.latest_token()
    async with auth_db.service() as service:
        await service.verify_email(token)
        with pytest.raises(InvalidActionToken):
            await service.verify_email(token)
    assert (
        await auth_db.connection.scalar(select(User.status).where(User.id == user_id))
        == UserStatus.ACTIVE
    )
    assert (
        await auth_db.connection.scalar(select(User.email_verified_at).where(User.id == user_id))
        is not None
    )


async def test_expired_and_wrong_purpose_tokens_denied(auth_db: AuthDatabase) -> None:
    await registered(auth_db)
    token = await auth_db.latest_token()
    async with auth_db.service() as service:
        with pytest.raises(InvalidActionToken):
            await service.reset_password(token, PASSWORD)
    await auth_db.connection.execute(
        update(AuthActionToken).values(expires_at=utcnow() - timedelta(seconds=1))
    )
    async with auth_db.service() as service:
        with pytest.raises(InvalidActionToken):
            await service.verify_email(token)


async def test_resend_invalidates_old_link_and_unknown_email_generic(auth_db: AuthDatabase) -> None:
    email, _ = await registered(auth_db)
    old = await auth_db.latest_token()
    async with auth_db.service() as service:
        await service.request_action("missing@example.org", "verify_email")
        await service.request_action(email, "verify_email")
    new = await auth_db.latest_token()
    assert old != new
    async with auth_db.service() as service:
        with pytest.raises(InvalidActionToken):
            await service.verify_email(old)
        await service.verify_email(new)


async def test_login_case_insensitive_and_me_with_hash_only_sessions(auth_db: AuthDatabase) -> None:
    email, user_id = await active(auth_db)
    async with auth_db.service() as service:
        tokens = await service.login(email.upper(), PASSWORD)
        principal = await service.authenticate(tokens.access_token)
        me = await service.me(principal)
        assert me.id == user_id and me.email == email
        assert not me.mfa_required
        assert me.permissions == sorted(
            [
                "profile.read_own",
                "profile.update_own",
                "comments.create",
                "comments.read_own",
                "comments.update_own",
                "comments.delete_own",
                "comments.report",
                "publications.like",
            ]
        )
        with pytest.raises(PermissionDenied):
            await service.roles(principal)
    record = (await auth_db.connection.execute(select(AuthSession.__table__))).mappings().one()
    assert record["access_hash"] == token_hash(tokens.access_token)
    assert record["refresh_hash"] == token_hash(tokens.refresh_token)


@pytest.mark.parametrize(
    "status", [UserStatus.PENDING, UserStatus.SUSPENDED, UserStatus.DISABLED, UserStatus.DELETED]
)
async def test_inactive_user_cannot_login_or_reuse_session(
    auth_db: AuthDatabase, status: UserStatus
) -> None:
    email, user_id = await active(auth_db)
    async with auth_db.service() as service:
        tokens = await service.login(email, PASSWORD)
    await auth_db.connection.execute(update(User).where(User.id == user_id).values(status=status))
    async with auth_db.service() as service:
        with pytest.raises(AuthError):
            await service.login(email, PASSWORD)
        with pytest.raises(AuthError):
            await service.authenticate(tokens.access_token)
        with pytest.raises(AuthError):
            await service.refresh(tokens.refresh_token)


async def test_bad_credentials_and_throttle_survive_failure(auth_db: AuthDatabase) -> None:
    email, _ = await active(auth_db)
    async with auth_db.service() as service:
        for _ in range(10):
            with pytest.raises(AuthError):
                await service.login(email, "Wrong password")
        with pytest.raises(RateLimited):
            await service.login(email, PASSWORD)
        with pytest.raises(AuthError):
            await service.login("missing@example.org", PASSWORD)
    assert (
        await auth_db.connection.scalar(
            select(func.count())
            .select_from(AuthEvent)
            .where(AuthEvent.action == "auth.login_failed")
        )
        == 11
    )


async def test_refresh_rotates_and_replay_revokes_family(auth_db: AuthDatabase) -> None:
    email, _ = await active(auth_db)
    async with auth_db.service() as service:
        old = await service.login(email, PASSWORD)
        new = await service.refresh(old.refresh_token)
        with pytest.raises(AuthError):
            await service.authenticate(old.access_token)
        await service.authenticate(new.access_token)
        with pytest.raises(AuthError):
            await service.refresh(old.refresh_token)
        with pytest.raises(AuthError):
            await service.authenticate(new.access_token)
    assert (
        await auth_db.connection.scalar(
            select(func.count())
            .select_from(AuthEvent)
            .where(AuthEvent.action == "auth.refresh_replay")
        )
        == 1
    )


async def test_expired_tokens_and_logout(auth_db: AuthDatabase) -> None:
    email, _ = await active(auth_db)
    async with auth_db.service() as service:
        tokens = await service.login(email, PASSWORD)
        principal = await service.authenticate(tokens.access_token)
        await service.logout(principal)
        with pytest.raises(AuthError):
            await service.authenticate(tokens.access_token)
        with pytest.raises(AuthError):
            await service.refresh(tokens.refresh_token)
        other = await service.login(email, PASSWORD)
    await auth_db.connection.execute(
        update(AuthSession).values(
            access_expires_at=utcnow() - timedelta(seconds=1),
            refresh_expires_at=utcnow() - timedelta(seconds=1),
        )
    )
    async with auth_db.service() as service:
        with pytest.raises(AuthError):
            await service.authenticate(other.access_token)
        with pytest.raises(AuthError):
            await service.refresh(other.refresh_token)


async def test_reset_password_single_use_and_revokes_all_sessions(auth_db: AuthDatabase) -> None:
    email, _ = await active(auth_db)
    async with auth_db.service() as service:
        tokens = await service.login(email, PASSWORD)
        await service.request_action(email, "reset_password")
    token = await auth_db.latest_token()
    async with auth_db.service() as service:
        await service.reset_password(token, "New test password 1234")
        with pytest.raises(InvalidActionToken):
            await service.reset_password(token, PASSWORD)
        with pytest.raises(AuthError):
            await service.authenticate(tokens.access_token)
        with pytest.raises(AuthError):
            await service.refresh(tokens.refresh_token)
        with pytest.raises(AuthError):
            await service.login(email, PASSWORD)
        await service.login(email, "New test password 1234")


async def test_bootstrap_admin_allows_password_login_and_refuses_second_admin(
    auth_db: AuthDatabase,
) -> None:
    email = f"admin-{uuid.uuid4()}@example.org"
    async with auth_db.service() as service:
        user_id = await service.bootstrap_admin(email, PASSWORD, "Operator")
        with pytest.raises(BootstrapRefused):
            await service.bootstrap_admin("other@example.org", PASSWORD, "Other")
        pair = await service.login(email, PASSWORD)
        assert not pair.mfa_required
        principal = await service.authenticate(pair.access_token)
        assert "roles.assign" in (await service.me(principal)).permissions
        assert len(await service.roles(principal)) == 5
        refreshed = await service.refresh(pair.refresh_token)
        await service.authenticate(refreshed.access_token)
    assert (
        await auth_db.connection.scalar(select(User.email_verified_at).where(User.id == user_id))
        is not None
    )


async def test_promote_existing_admin_requires_password_and_runs_only_once(
    auth_db: AuthDatabase,
) -> None:
    email = f"admin-{uuid.uuid4()}@example.org"
    async with auth_db.service() as service:
        user_id = await service.bootstrap_admin(email, PASSWORD, "Operator")
        with pytest.raises(AuthError):
            await service.bootstrap_super_admin(email, "wrong password")
        with pytest.raises(AuthError):
            await service.bootstrap_super_admin("missing@example.org", PASSWORD)
        reader_email, _ = await registered(auth_db)
        with pytest.raises(AuthError):
            await service.bootstrap_super_admin(reader_email, PASSWORD)
        assert await service.bootstrap_super_admin(email, PASSWORD) == user_id
        with pytest.raises(SuperAdminBootstrapRefused):
            await service.bootstrap_super_admin(email, PASSWORD)
        pair = await service.login(email, PASSWORD)
        principal = await service.authenticate(pair.access_token)
        assert set((await service.me(principal)).permissions) == set(PermissionCode)
    assert await auth_db.connection.scalar(
        select(func.count()).select_from(AuthEvent).where(
            AuthEvent.action == "auth.super_admin_bootstrapped", AuthEvent.user_id == user_id
        )
    ) == 1


async def test_existing_mfa_enrollment_does_not_block_password_login(
    auth_db: AuthDatabase,
) -> None:
    email, principal, codes = await enroll_admin(auth_db)
    assert len(codes) == 8
    async with auth_db.service() as service:
        assert len(await service.roles(principal)) == 5
        assert {permission.code for permission in await service.permissions(principal)} == set(
            PermissionCode
        )
        with pytest.raises(MFAAlreadyConfigured):
            await service.start_mfa(principal, PASSWORD)
        pair = await service.login(email, PASSWORD)
        assert not pair.mfa_required
    mfa = (await auth_db.connection.execute(select(AuthMFA.__table__))).mappings().one()
    secret = decrypt(auth_db.settings, mfa["secret_ciphertext"])
    assert secret not in mfa["secret_ciphertext"]
    async with auth_db.service() as service:
        pair = await service.login(email, PASSWORD)
        principal = await service.authenticate(pair.access_token)
        assert len(await service.roles(principal)) == 5
    hashes = set(await auth_db.connection.scalars(select(MFARecoveryCode.token_hash)))
    assert hashes == {token_hash(c) for c in codes}


async def test_admin_role_changes_preserve_permissions_and_live_revocation(
    auth_db: AuthDatabase,
) -> None:
    _, admin, _ = await enroll_admin(auth_db)
    email, user_id = await active(auth_db)
    async with auth_db.service() as service:
        pair = await service.login(email, PASSWORD)
        principal = await service.authenticate(pair.access_token)
        with pytest.raises(PermissionDenied):
            await service.change_role(principal, user_id, "admin")
        assignment = await service.change_role(admin, user_id, "reporter")
        assert assignment.assigned_by == admin.user_id
        assert not (await service.me(principal)).mfa_required
        assert "reporting.propose" in (await service.me(principal)).permissions
        await service.change_role(admin, user_id, "reporter", revoke=True)
        assert not (await service.me(principal)).mfa_required
        # Revoking the administrator is immediately reflected on existing sessions.
        await service.change_role(admin, admin.user_id, "admin", revoke=True)
        with pytest.raises(PermissionDenied):
            await service.roles(admin)


async def test_me_requires_own_profile_permission(auth_db: AuthDatabase) -> None:
    email, user_id = await active(auth_db)
    async with auth_db.service() as service:
        pair = await service.login(email, PASSWORD)
        principal = await service.authenticate(pair.access_token)
    await auth_db.connection.execute(
        update(UserRole).where(UserRole.user_id == user_id).values(revoked_at=utcnow())
    )
    async with auth_db.service() as service:
        with pytest.raises(PermissionDenied):
            await service.me(principal)


async def test_missing_encryption_key_rolls_back_registration(auth_db: AuthDatabase) -> None:
    async with auth_db.service() as service:
        service.settings = service.settings.model_copy(update={"auth_encryption_key": None})
        with pytest.raises(AuthConfigurationError):
            await service.register("example@example.org", PASSWORD, "Example")
    assert await auth_db.connection.scalar(select(func.count()).select_from(User)) == 0
    assert await auth_db.connection.scalar(select(func.count()).select_from(AuthMail)) == 0


async def test_pending_verification_cannot_reactivate_suspended_account(
    auth_db: AuthDatabase,
) -> None:
    _, user_id = await registered(auth_db)
    token = await auth_db.latest_token()
    await auth_db.connection.execute(
        update(User).where(User.id == user_id).values(status=UserStatus.SUSPENDED)
    )
    async with auth_db.service() as service:
        with pytest.raises(InvalidActionToken):
            await service.verify_email(token)
    assert (
        await auth_db.connection.scalar(select(User.status).where(User.id == user_id))
        == UserStatus.SUSPENDED
    )


async def test_bootstrap_cannot_promote_existing_registered_account(auth_db: AuthDatabase) -> None:
    email, _ = await registered(auth_db)
    async with auth_db.service() as service:
        with pytest.raises(BootstrapRefused):
            await service.bootstrap_admin(email, PASSWORD, "Operator")


async def test_downgrade_refuses_to_destroy_authentication_audit(auth_db: AuthDatabase) -> None:
    from alembic.config import Config
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from alembic.script import ScriptDirectory
    from sqlalchemy import Connection

    await registered(auth_db)

    def downgrade(sync_connection: Connection) -> None:
        revision = ScriptDirectory.from_config(Config("alembic.ini")).get_revision(
            "0003_authentication"
        )
        assert revision is not None
        with Operations.context(MigrationContext.configure(sync_connection)):
            revision.module.downgrade()

    with pytest.raises(RuntimeError, match="audit history must be preserved"):
        await auth_db.connection.run_sync(downgrade)
    assert await auth_db.connection.scalar(select(func.count()).select_from(AuthEvent)) == 1
