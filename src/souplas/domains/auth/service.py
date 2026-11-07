import json
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

import pyotp
from sqlalchemy import case, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from souplas.core.config import Settings
from souplas.domains.auth.errors import (
    AccountAlreadyActive,
    AuthConfigurationError,
    AuthError,
    BootstrapRefused,
    InvalidActionToken,
    MFAAlreadyConfigured,
    MFARequired,
    MFASetupRequired,
    RateLimited,
)
from souplas.domains.auth.security import (
    decrypt,
    encrypt,
    hash_password,
    new_token,
    token_hash,
    totp_counter,
    utcnow,
    verify_password,
)
from souplas.domains.identity import rbac
from souplas.domains.identity.rbac import IdentityNotFound
from souplas.models.auth import (
    AuthActionToken,
    AuthEvent,
    AuthMail,
    AuthMFA,
    AuthSession,
    AuthThrottle,
    MFARecoveryCode,
)
from souplas.models.identity import Permission, Role, User, UserProfile, UserRole, UserStatus
from souplas.schemas.auth import MeResponse, TokenResponse, UserAdminResponse


@dataclass(frozen=True)
class Principal:
    user_id: uuid.UUID
    session_id: uuid.UUID


class AuthService:
    def __init__(
        self, session: AsyncSession, settings: Settings, clock: Callable[[], datetime] = utcnow
    ) -> None:
        self.session = session
        self.settings = settings
        self.clock = clock

    def _event(
        self, user_id: uuid.UUID | None, action: str, details: dict[str, str] | None = None
    ) -> None:
        self.session.add(
            AuthEvent(
                user_id=user_id, action=action, occurred_at=self.clock(), details=details or {}
            )
        )

    @staticmethod
    def _active(user: User) -> bool:
        return (
            user.status == UserStatus.ACTIVE
            and user.deleted_at is None
            and (user.email_verified_at is not None or user.admin_approved_at is not None)
        )

    async def _consume_limit(self, key: str, limit: int, seconds: int) -> bool:
        now = self.clock()
        expired = AuthThrottle.window_started_at <= now - timedelta(seconds=seconds)
        statement = (
            insert(AuthThrottle)
            .values(key_hash=token_hash(key), window_started_at=now, attempts=1)
            .on_conflict_do_update(
                index_elements=[AuthThrottle.key_hash],
                set_={
                    "window_started_at": case((expired, now), else_=AuthThrottle.window_started_at),
                    "attempts": case((expired, 1), else_=AuthThrottle.attempts + 1),
                },
            )
            .returning(AuthThrottle.attempts)
        )
        attempts = await self.session.scalar(statement)
        return attempts is not None and attempts <= limit

    async def rate_limit(self, key: str, limit: int, seconds: int) -> None:
        async with self.session.begin():
            allowed = await self._consume_limit(key, limit, seconds)
        if not allowed:
            raise RateLimited(seconds)

    async def _reader_role(self) -> Role:
        role = await self.session.scalar(select(Role).where(Role.code == "reader"))
        if role is None:
            raise AuthConfigurationError()
        return role

    async def _issue_action(self, user: User, purpose: str) -> None:
        now = self.clock()
        lifetime = timedelta(hours=24) if purpose == "verify_email" else timedelta(minutes=30)
        token = new_token()
        payload = json.dumps(
            {
                "recipient": user.email,
                "subject": "SouPlas - verification email"
                if purpose == "verify_email"
                else "SouPlas - reinitialisation du mot de passe",
                "body": f"Votre jeton SouPlas pour {purpose} :\n{token}\n"
                "Utilisez-le dans le formulaire correspondant de SouPlas. "
                "Ne partagez pas ce jeton. Ignorez cet email si vous n'etes pas "
                "a l'origine de la demande.",
            }
        )
        ciphertext = encrypt(self.settings, payload)
        await self.session.execute(
            update(AuthActionToken)
            .where(
                AuthActionToken.user_id == user.id,
                AuthActionToken.purpose == purpose,
                AuthActionToken.used_at.is_(None),
            )
            .values(used_at=now)
        )
        self.session.add(
            AuthActionToken(
                user_id=user.id,
                purpose=purpose,
                token_hash=token_hash(token),
                created_at=now,
                expires_at=now + lifetime,
            )
        )
        self.session.add(
            AuthMail(
                payload_ciphertext=ciphertext,
                created_at=now,
                expires_at=now + lifetime,
            )
        )

    async def register(self, email: str, password: str, display_name: str) -> None:
        hashed = await hash_password(password)
        async with self.session.begin():
            # The unique CITEXT email also handles concurrent registrations. The
            # conflict path never replaces credentials or exposes account existence.
            user_id = uuid.uuid4()
            statement = (
                insert(User)
                .values(
                    id=user_id,
                    email=email,
                    password_hash=hashed,
                    status=UserStatus.PENDING,
                    auth_provider="local",
                )
                .on_conflict_do_nothing(index_elements=[User.email])
                .returning(User.id)
            )
            inserted = await self.session.scalar(statement)
            if inserted is None:
                return
            user = await self.session.get(User, user_id)
            if user is None:
                raise AuthConfigurationError()
            reader = await self._reader_role()
            self.session.add_all(
                [
                    UserProfile(user_id=user.id, display_name=display_name),
                    UserRole(user_id=user.id, role_id=reader.id, assigned_by=user.id),
                ]
            )
            await self._issue_action(user, "verify_email")
            self._event(user.id, "auth.registered")

    async def request_action(self, email: str, purpose: str) -> None:
        if purpose not in {"verify_email", "reset_password"}:
            raise InvalidActionToken()
        async with self.session.begin():
            user = await self.session.scalar(
                select(User).where(User.email == email).with_for_update()
            )
            if user is None or user.deleted_at is not None or user.auth_provider != "local":
                return
            if purpose == "verify_email":
                eligible = (
                    user.status in {UserStatus.PENDING, UserStatus.ACTIVE}
                    and user.email_verified_at is None
                )
            else:
                eligible = self._active(user)
            if eligible:
                # Prevent repeated requests from invalidating links and flooding mail.
                if await self._consume_limit(f"mail:{purpose}:{user.id}", 3, 3600):
                    await self._issue_action(user, purpose)
                    self._event(user.id, f"auth.{purpose}_requested")

    async def _action(self, token: str, purpose: str) -> tuple[User, AuthActionToken]:
        action = await self.session.scalar(
            select(AuthActionToken).where(
                AuthActionToken.token_hash == token_hash(token),
                AuthActionToken.purpose == purpose,
            )
        )
        if action is None:
            raise InvalidActionToken()
        user = await self.session.scalar(
            select(User).where(User.id == action.user_id).with_for_update()
        )
        await self.session.refresh(action)
        if (
            user is None
            or user.deleted_at is not None
            or action.used_at is not None
            or action.expires_at <= self.clock()
        ):
            raise InvalidActionToken()
        return user, action

    async def verify_email(self, token: str) -> None:
        async with self.session.begin():
            user, action = await self._action(token, "verify_email")
            if (
                user.status not in {UserStatus.PENDING, UserStatus.ACTIVE}
                or user.email_verified_at is not None
            ):
                raise InvalidActionToken()
            action.used_at = self.clock()
            user.email_verified_at = self.clock()
            user.status = UserStatus.ACTIVE
            self._event(user.id, "auth.email_verified")

    async def reset_password(self, token: str, password: str) -> None:
        hashed = await hash_password(password)
        async with self.session.begin():
            user, action = await self._action(token, "reset_password")
            if not self._active(user):
                raise InvalidActionToken()
            user.password_hash = hashed
            action.used_at = self.clock()
            await self._revoke_sessions(user.id, "password_reset")
            await self.session.execute(
                update(AuthActionToken)
                .where(
                    AuthActionToken.user_id == user.id,
                    AuthActionToken.purpose == "reset_password",
                    AuthActionToken.used_at.is_(None),
                )
                .values(used_at=self.clock())
            )
            self._event(user.id, "auth.password_reset")

    async def _needs_mfa(self, user_id: uuid.UUID, verified: bool) -> bool:
        if verified:
            return False
        internal = await self.session.scalar(
            select(UserRole.id)
            .join(Role)
            .where(
                UserRole.user_id == user_id,
                UserRole.revoked_at.is_(None),
                Role.code.in_(("admin", "editor", "reporter")),
            )
            .limit(1)
        )
        mfa = await self.session.get(AuthMFA, user_id)
        return internal is not None or (mfa is not None and mfa.confirmed_at is not None)

    async def _check_mfa(self, user_id: uuid.UUID, code: str, mfa: AuthMFA) -> bool:
        counter = totp_counter(
            decrypt(self.settings, mfa.secret_ciphertext), code, self.clock(), mfa.last_counter
        )
        if counter is not None:
            mfa.last_counter = counter
            return True
        recovery = await self.session.scalar(
            select(MFARecoveryCode).where(
                MFARecoveryCode.user_id == user_id,
                MFARecoveryCode.token_hash == token_hash(code),
                MFARecoveryCode.used_at.is_(None),
            )
        )
        if recovery is not None:
            recovery.used_at = self.clock()
            self._event(user_id, "auth.mfa_recovery_used")
            return True
        return False

    async def _new_session(
        self,
        user_id: uuid.UUID,
        verified: bool,
        family_id: uuid.UUID | None = None,
        refresh_deadline: datetime | None = None,
    ) -> TokenResponse:
        access, refresh = new_token(), new_token()
        now = self.clock()
        restricted = await self._needs_mfa(user_id, verified)
        access_minutes = 10 if restricted else self.settings.auth_access_minutes
        deadline = refresh_deadline or now + timedelta(days=self.settings.auth_refresh_days)
        if restricted:
            deadline = min(deadline, now + timedelta(minutes=10))
        self.session.add(
            AuthSession(
                user_id=user_id,
                family_id=family_id or uuid.uuid4(),
                access_hash=token_hash(access),
                refresh_hash=token_hash(refresh),
                access_expires_at=min(now + timedelta(minutes=access_minutes), deadline),
                refresh_expires_at=deadline,
                mfa_verified=verified,
                created_at=now,
            )
        )
        return TokenResponse(
            access_token=access,
            refresh_token=refresh,
            expires_in=int(
                (min(now + timedelta(minutes=access_minutes), deadline) - now).total_seconds()
            ),
            mfa_required=restricted,
        )

    async def login(self, email: str, password: str, code: str | None = None) -> TokenResponse:
        result = None
        failure: AuthError = AuthError()
        async with self.session.begin():
            if not await self._consume_limit(f"login:{email.casefold()}", 10, 900):
                failure = RateLimited(900)
            else:
                user = await self.session.scalar(
                    select(User).where(User.email == email).with_for_update()
                )
                valid_password = await verify_password(
                    password, user.password_hash if user else None
                )
                if (
                    valid_password
                    and user is not None
                    and user.auth_provider == "local"
                    and user.password_hash is not None
                    and self._active(user)
                ):
                    mfa = await self.session.get(AuthMFA, user.id)
                    verified = False
                    if mfa is not None and mfa.confirmed_at is not None:
                        if code is None:
                            failure = MFARequired()
                        else:
                            verified = await self._check_mfa(user.id, code, mfa)
                        if not verified:
                            self._event(user.id, "auth.login_failed")
                        else:
                            result = await self._new_session(user.id, True)
                    else:
                        result = await self._new_session(user.id, False)
                    if result is not None:
                        user.last_login_at = self.clock()
                        self._event(user.id, "auth.login")
                else:
                    self._event(user.id if user else None, "auth.login_failed")
        if result is None:
            raise failure
        return result

    async def refresh(self, token: str) -> TokenResponse:
        result = None
        async with self.session.begin():
            record = await self.session.scalar(
                select(AuthSession).where(AuthSession.refresh_hash == token_hash(token))
            )
            if record is not None:
                user = await self.session.scalar(
                    select(User).where(User.id == record.user_id).with_for_update()
                )
                await self.session.refresh(record)
                if record.revoked_reason == "rotated":
                    await self.session.execute(
                        update(AuthSession)
                        .where(
                            AuthSession.family_id == record.family_id,
                            AuthSession.revoked_at.is_(None),
                        )
                        .values(revoked_at=self.clock(), revoked_reason="refresh_replay")
                    )
                    self._event(record.user_id, "auth.refresh_replay")
                elif (
                    record.revoked_at is None
                    and record.refresh_expires_at > self.clock()
                    and user is not None
                    and self._active(user)
                    and not await self._needs_mfa(user.id, record.mfa_verified)
                ):
                    record.revoked_at, record.revoked_reason = self.clock(), "rotated"
                    result = await self._new_session(
                        user.id, record.mfa_verified, record.family_id, record.refresh_expires_at
                    )
                    self._event(user.id, "auth.session_refreshed")
        if result is None:
            raise AuthError()
        return result

    async def _principal(self, principal: Principal) -> tuple[User, AuthSession]:
        user = await self.session.get(User, principal.user_id, populate_existing=True)
        record = await self.session.get(AuthSession, principal.session_id, populate_existing=True)
        if (
            user is None
            or record is None
            or record.user_id != user.id
            or not self._active(user)
            or record.revoked_at is not None
            or record.access_expires_at <= self.clock()
        ):
            raise AuthError()
        return user, record

    async def authenticate(self, token: str) -> Principal:
        if not 20 <= len(token) <= 200:
            raise AuthError()
        async with self.session.begin():
            record = await self.session.scalar(
                select(AuthSession).where(AuthSession.access_hash == token_hash(token))
            )
            if record is None:
                raise AuthError()
            principal = Principal(record.user_id, record.id)
            await self._principal(principal)
            return principal

    async def _revoke_sessions(
        self, user_id: uuid.UUID, reason: str, except_id: uuid.UUID | None = None
    ) -> None:
        statement = update(AuthSession).where(
            AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None)
        )
        if except_id is not None:
            statement = statement.where(AuthSession.id != except_id)
        await self.session.execute(statement.values(revoked_at=self.clock(), revoked_reason=reason))

    async def logout(self, principal: Principal) -> None:
        async with self.session.begin():
            await self.session.scalar(
                select(User.id).where(User.id == principal.user_id).with_for_update()
            )
            user, record = await self._principal(principal)
            await self.session.execute(
                update(AuthSession)
                .where(AuthSession.family_id == record.family_id, AuthSession.revoked_at.is_(None))
                .values(revoked_at=self.clock(), revoked_reason="logout")
            )
            self._event(user.id, "auth.logout")

    async def me(self, principal: Principal) -> MeResponse:
        async with self.session.begin():
            user, record = await self._principal(principal)
            await rbac.require_permission(
                self.session, user.id, rbac.PermissionCode.PROFILE_READ_OWN
            )
            profile = await self.session.get(UserProfile, user.id)
            mfa = await self.session.get(AuthMFA, user.id)
            restricted = await self._needs_mfa(user.id, record.mfa_verified)
            permissions = (
                [] if restricted else sorted(await rbac.get_permissions(self.session, user.id))
            )
            return MeResponse(
                id=user.id,
                email=user.email,
                display_name=profile.display_name if profile else "",
                status=user.status.value,
                email_verified=user.email_verified_at is not None,
                permissions=permissions,
                mfa_enabled=mfa is not None and mfa.confirmed_at is not None,
                mfa_required=restricted,
            )

    async def start_mfa(self, principal: Principal, password: str) -> str:
        async with self.session.begin():
            await self.session.scalar(
                select(User.id).where(User.id == principal.user_id).with_for_update()
            )
            user, _ = await self._principal(principal)
            if not await verify_password(password, user.password_hash):
                raise AuthError()
            mfa = await self.session.get(AuthMFA, user.id)
            if mfa is not None and mfa.confirmed_at is not None:
                raise MFAAlreadyConfigured()
            secret = pyotp.random_base32()
            ciphertext = encrypt(self.settings, secret)
            if mfa is None:
                self.session.add(
                    AuthMFA(
                        user_id=user.id,
                        secret_ciphertext=ciphertext,
                        created_at=self.clock(),
                        last_counter=-1,
                    )
                )
            else:
                mfa.secret_ciphertext, mfa.created_at, mfa.last_counter = (
                    ciphertext,
                    self.clock(),
                    -1,
                )
            self._event(user.id, "auth.mfa_enrollment_started")
            return pyotp.TOTP(secret).provisioning_uri(name=user.email, issuer_name="SouPlas")

    async def confirm_mfa(self, principal: Principal, code: str) -> list[str]:
        async with self.session.begin():
            await self.session.scalar(
                select(User.id).where(User.id == principal.user_id).with_for_update()
            )
            user, record = await self._principal(principal)
            mfa = await self.session.get(AuthMFA, user.id)
            if mfa is None or mfa.created_at + timedelta(minutes=10) <= self.clock():
                raise AuthError()
            if mfa.confirmed_at is not None:
                raise MFAAlreadyConfigured()
            counter = totp_counter(
                decrypt(self.settings, mfa.secret_ciphertext), code, self.clock(), -1
            )
            if counter is None:
                raise AuthError()
            mfa.confirmed_at, mfa.last_counter = self.clock(), counter
            record.mfa_verified = True
            record.access_expires_at = self.clock() + timedelta(
                minutes=self.settings.auth_access_minutes
            )
            record.refresh_expires_at = self.clock() + timedelta(
                days=self.settings.auth_refresh_days
            )
            await self._revoke_sessions(user.id, "mfa_enabled", except_id=record.id)
            codes = [new_token() for _ in range(8)]
            self.session.add_all(
                [MFARecoveryCode(user_id=user.id, token_hash=token_hash(c)) for c in codes]
            )
            self._event(user.id, "auth.mfa_enabled")
            return codes

    async def authorize(self, principal: Principal, permission: str) -> None:
        user, record = await self._principal(principal)
        if await self._needs_mfa(user.id, record.mfa_verified):
            raise MFASetupRequired()
        await rbac.require_permission(self.session, user.id, permission)

    async def roles(self, principal: Principal) -> list[Role]:
        async with self.session.begin():
            await self.authorize(principal, rbac.PermissionCode.ROLES_READ)
            return list(await self.session.scalars(select(Role).order_by(Role.priority)))

    async def permissions(self, principal: Principal) -> list[Permission]:
        async with self.session.begin():
            await self.authorize(principal, rbac.PermissionCode.PERMISSIONS_READ)
            return list(await self.session.scalars(select(Permission).order_by(Permission.code)))

    async def users(
        self, principal: Principal, query: str | None, limit: int, offset: int
    ) -> list[UserAdminResponse]:
        async with self.session.begin():
            await self.authorize(principal, rbac.PermissionCode.USERS_READ)
            statement = (
                select(User, UserProfile.display_name)
                .join(UserProfile, UserProfile.user_id == User.id)
                .where(User.deleted_at.is_(None))
                .order_by(User.created_at.desc(), User.id)
                .limit(limit)
                .offset(offset)
            )
            if query:
                escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                pattern = f"%{escaped}%"
                statement = statement.where(
                    or_(
                        User.email.ilike(pattern, escape="\\"),
                        UserProfile.display_name.ilike(pattern, escape="\\"),
                    )
                )
            rows = (await self.session.execute(statement)).all()
            if not rows:
                return []
            ids = [user.id for user, _ in rows]
            roles = (
                await self.session.execute(
                    select(UserRole.user_id, Role.code)
                    .join(Role, Role.id == UserRole.role_id)
                    .where(UserRole.user_id.in_(ids), UserRole.revoked_at.is_(None))
                )
            ).all()
            by_user: dict[uuid.UUID, list[str]] = {user_id: [] for user_id in ids}
            for user_id, code in roles:
                by_user[user_id].append(code)
            return [
                UserAdminResponse(
                    id=user.id,
                    email=user.email,
                    display_name=name,
                    status=user.status.value,
                    email_verified=user.email_verified_at is not None,
                    admin_approved=user.admin_approved_at is not None,
                    roles=sorted(by_user[user.id]),
                )
                for user, name in rows
            ]

    async def activate_user(self, principal: Principal, user_id: uuid.UUID) -> None:
        async with self.session.begin():
            # Serialize approval and grant changes with the same stable lock order.
            await self.session.scalars(
                select(User.id)
                .where(User.id.in_((principal.user_id, user_id)))
                .order_by(User.id)
                .with_for_update()
            )
            await self.authorize(principal, rbac.PermissionCode.USERS_ACTIVATE)
            user = await self.session.get(User, user_id)
            if user is None or user.deleted_at is not None:
                raise IdentityNotFound()
            if user.status != UserStatus.PENDING or user.auth_provider != "local":
                raise AccountAlreadyActive()
            user.status = UserStatus.ACTIVE
            user.admin_approved_at = self.clock()
            self._event(principal.user_id, "auth.user_approved", {"target_user_id": str(user_id)})

    async def change_role(
        self, principal: Principal, user_id: uuid.UUID, role_code: str, revoke: bool = False
    ) -> UserRole:
        async with self.session.begin():
            await self.session.scalars(
                select(User.id)
                .where(User.id.in_((principal.user_id, user_id)))
                .order_by(User.id)
                .with_for_update()
            )
            permission = (
                rbac.PermissionCode.ROLES_REVOKE if revoke else rbac.PermissionCode.ROLES_ASSIGN
            )
            await self.authorize(principal, permission)
            operation = rbac.revoke_role if revoke else rbac.assign_role
            assignment = await operation(
                self.session, actor_id=principal.user_id, user_id=user_id, role_code=role_code
            )
            self._event(
                principal.user_id,
                "auth.role_revoked" if revoke else "auth.role_assigned",
                {"target_user_id": str(user_id), "role_code": role_code},
            )
            return assignment

    async def bootstrap_admin(self, email: str, password: str, display_name: str) -> uuid.UUID:
        hashed = await hash_password(password)
        async with self.session.begin():
            # Lock the catalogue row to serialize first-admin provisioning.
            admin = await self.session.scalar(
                select(Role).where(Role.code == "admin").with_for_update()
            )
            if admin is None:
                raise AuthConfigurationError()
            existing = await self.session.scalar(
                select(UserRole.id)
                .where(UserRole.role_id == admin.id, UserRole.revoked_at.is_(None))
                .limit(1)
            )
            email_exists = await self.session.scalar(select(User.id).where(User.email == email))
            if existing is not None or email_exists is not None:
                raise BootstrapRefused()
            user_id = uuid.uuid4()
            created = await self.session.scalar(
                insert(User)
                .values(
                    id=user_id,
                    email=email,
                    password_hash=hashed,
                    status=UserStatus.ACTIVE,
                    email_verified_at=self.clock(),
                    auth_provider="local",
                )
                .on_conflict_do_nothing(index_elements=[User.email])
                .returning(User.id)
            )
            if created is None:
                raise BootstrapRefused()
            self.session.add_all(
                [
                    UserProfile(user_id=user_id, display_name=display_name),
                    UserRole(user_id=user_id, role_id=admin.id, assigned_by=user_id),
                ]
            )
            self._event(user_id, "auth.admin_bootstrapped", {"source": "local_operator"})
            return user_id
