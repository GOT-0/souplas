import re
import uuid
from datetime import datetime
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    field_validator,
    model_validator,
)


class AuthInput(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class PasswordInput(AuthInput):
    password: SecretStr
    confirm_password: SecretStr | None = None

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: SecretStr) -> SecretStr:
        if not 12 <= len(value.get_secret_value()) <= 128:
            raise ValueError("Le mot de passe doit contenir de 12 a 128 caracteres.")
        return value

    @model_validator(mode="after")
    def passwords_match(self) -> "PasswordInput":
        if (
            self.confirm_password is not None
            and self.password.get_secret_value() != self.confirm_password.get_secret_value()
        ):
            raise ValueError("Les mots de passe ne correspondent pas.")
        return self


class RegisterInput(PasswordInput):
    email: EmailStr
    display_name: str = Field(min_length=1, max_length=100)
    return_to: str | None = Field(default=None, max_length=180)

    @field_validator("display_name")
    @classmethod
    def trim_display_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Le nom est obligatoire.")
        return value

    @field_validator("return_to")
    @classmethod
    def valid_article_return(cls, value: str | None) -> str | None:
        if value is not None and not re.fullmatch(
            r"/(?:fr|ht|en)/articles/[a-z0-9]+(?:-[a-z0-9]+)*", value
        ):
            raise ValueError("Le lien de retour est invalide.")
        return value


class EmailInput(AuthInput):
    email: EmailStr


class LoginInput(AuthInput):
    email: EmailStr
    password: SecretStr = Field(min_length=1, max_length=128)


class TokenInput(AuthInput):
    token: SecretStr = Field(min_length=20, max_length=200)


class RefreshInput(AuthInput):
    refresh_token: SecretStr = Field(min_length=20, max_length=200)


class ResetPasswordInput(PasswordInput):
    token: SecretStr = Field(min_length=20, max_length=200)


class ProfileUpdateInput(AuthInput):
    display_name: str = Field(min_length=1, max_length=100)

    @field_validator("display_name")
    @classmethod
    def trim_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Le nom est obligatoire.")
        return value


class PreferencesInput(AuthInput):
    preferred_language: Literal["fr", "ht", "en"]
    notification_email_enabled: bool


class EmailChangeInput(AuthInput):
    email: EmailStr
    current_password: SecretStr = Field(min_length=1, max_length=128)


class PasswordChangeInput(PasswordInput):
    current_password: SecretStr = Field(min_length=1, max_length=128)


class DeletionRequestInput(AuthInput):
    current_password: SecretStr = Field(min_length=1, max_length=128)
    confirmation: Literal["SUPPRIMER"]


class MFAConfirmInput(AuthInput):
    code: SecretStr = Field(min_length=6, max_length=6)


class MFAStartInput(AuthInput):
    password: SecretStr = Field(min_length=1, max_length=128)


class MessageResponse(BaseModel):
    message: str = "Si la demande est applicable, un email sera envoye."
    email_configured: bool = True


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    mfa_required: bool


class MeResponse(BaseModel):
    id: uuid.UUID
    email: str
    display_name: str
    status: str
    email_verified: bool
    permissions: list[str]
    mfa_enabled: bool
    mfa_required: bool
    created_at: datetime
    preferred_language: Literal["fr", "ht", "en"]
    notification_email_enabled: bool
    avatar_url: str | None
    deletion_requested_at: datetime | None


class MFAStartResponse(BaseModel):
    provisioning_uri: str


class MFAConfirmResponse(BaseModel):
    recovery_codes: list[str]


class RoleChangeInput(AuthInput):
    role_code: str = Field(min_length=1, max_length=50)


class RoleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    code: str
    name: str
    priority: int


class PermissionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    code: str
    description: str | None


class RoleAssignmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    user_id: uuid.UUID
    role_id: uuid.UUID
    assigned_by: uuid.UUID | None
    assigned_at: datetime
    revoked_by: uuid.UUID | None
    revoked_at: datetime | None


class UserAdminResponse(BaseModel):
    id: uuid.UUID
    email: str
    display_name: str
    status: str
    email_verified: bool
    admin_approved: bool
    roles: list[str]
