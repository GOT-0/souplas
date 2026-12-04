import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, File, Response, UploadFile

from souplas.api.dependencies import (
    AuthDomain,
    CurrentPrincipal,
    rate_limit_mfa,
    rate_limit_request,
)
from souplas.domains.auth.mail import send_pending_mail
from souplas.schemas.auth import (
    DeletionRequestInput,
    EmailChangeInput,
    EmailInput,
    LoginInput,
    MeResponse,
    MessageResponse,
    MFAConfirmInput,
    MFAConfirmResponse,
    MFAStartInput,
    MFAStartResponse,
    PasswordChangeInput,
    PreferencesInput,
    ProfileUpdateInput,
    RefreshInput,
    RegisterInput,
    ResetPasswordInput,
    TokenInput,
    TokenResponse,
)

router = APIRouter(dependencies=[Depends(rate_limit_request)])
avatar_router = APIRouter()


@router.post("/register", response_model=MessageResponse, status_code=202)
async def register(
    body: RegisterInput, background: BackgroundTasks, service: AuthDomain
) -> MessageResponse:
    await service.register(
        str(body.email), body.password.get_secret_value(), body.display_name, body.return_to
    )
    background.add_task(send_pending_mail)
    return MessageResponse(
        email_configured=bool(service.settings.smtp_host and service.settings.smtp_from)
    )


@router.post("/verify-email", status_code=204)
async def verify_email(body: TokenInput, service: AuthDomain) -> Response:
    await service.verify_email(body.token.get_secret_value())
    return Response(status_code=204)


@router.post("/resend-verification", response_model=MessageResponse, status_code=202)
async def resend_verification(
    body: EmailInput, background: BackgroundTasks, service: AuthDomain
) -> MessageResponse:
    await service.request_action(str(body.email), "verify_email")
    background.add_task(send_pending_mail)
    return MessageResponse(
        email_configured=bool(service.settings.smtp_host and service.settings.smtp_from)
    )


@router.post("/forgot-password", response_model=MessageResponse, status_code=202)
async def forgot_password(
    body: EmailInput, background: BackgroundTasks, service: AuthDomain
) -> MessageResponse:
    await service.request_action(str(body.email), "reset_password")
    background.add_task(send_pending_mail)
    return MessageResponse(
        email_configured=bool(service.settings.smtp_host and service.settings.smtp_from)
    )


@router.post("/reset-password", status_code=204)
async def reset_password(body: ResetPasswordInput, service: AuthDomain) -> Response:
    await service.reset_password(body.token.get_secret_value(), body.password.get_secret_value())
    return Response(status_code=204)


@router.post("/login", response_model=TokenResponse)
async def login(body: LoginInput, service: AuthDomain) -> TokenResponse:
    return await service.login(str(body.email), body.password.get_secret_value())


@router.post("/refresh", response_model=TokenResponse)
async def refresh(body: RefreshInput, service: AuthDomain) -> TokenResponse:
    return await service.refresh(body.refresh_token.get_secret_value())


@router.post("/logout", status_code=204)
async def logout(service: AuthDomain, principal: CurrentPrincipal) -> Response:
    await service.logout(principal)
    return Response(status_code=204)


@router.get("/me", response_model=MeResponse)
async def me(service: AuthDomain, principal: CurrentPrincipal) -> MeResponse:
    return await service.me(principal)


@router.patch("/me", status_code=204)
async def update_profile(
    body: ProfileUpdateInput, service: AuthDomain, principal: CurrentPrincipal
) -> Response:
    await service.update_profile(principal, body.display_name)
    return Response(status_code=204)


@router.patch("/preferences", status_code=204)
async def update_preferences(
    body: PreferencesInput, service: AuthDomain, principal: CurrentPrincipal
) -> Response:
    await service.update_preferences(
        principal, body.preferred_language, body.notification_email_enabled
    )
    return Response(status_code=204)


@router.post("/change-password", status_code=204)
async def change_password(
    body: PasswordChangeInput, service: AuthDomain, principal: CurrentPrincipal
) -> Response:
    await service.change_password(
        principal, body.current_password.get_secret_value(), body.password.get_secret_value()
    )
    return Response(status_code=204)


@router.post("/change-email", response_model=MessageResponse, status_code=202)
async def change_email(
    body: EmailChangeInput,
    background: BackgroundTasks,
    service: AuthDomain,
    principal: CurrentPrincipal,
) -> MessageResponse:
    await service.request_email_change(
        principal, str(body.email), body.current_password.get_secret_value()
    )
    background.add_task(send_pending_mail)
    return MessageResponse(
        email_configured=bool(service.settings.smtp_host and service.settings.smtp_from)
    )


@router.post("/confirm-email-change", status_code=204)
async def confirm_email_change(body: TokenInput, service: AuthDomain) -> Response:
    await service.confirm_email_change(body.token.get_secret_value())
    return Response(status_code=204)


@router.post("/deletion-request", status_code=204)
async def request_deletion(
    body: DeletionRequestInput, service: AuthDomain, principal: CurrentPrincipal
) -> Response:
    await service.request_deletion(principal, body.current_password.get_secret_value())
    return Response(status_code=204)


@router.post("/avatar", status_code=201)
async def upload_avatar(
    file: Annotated[UploadFile, File()], service: AuthDomain, principal: CurrentPrincipal
) -> dict[str, str]:
    try:
        return {"avatar_url": await service.upload_avatar(principal, file)}
    finally:
        await file.close()


@avatar_router.get("/avatar/{user_id}", response_class=Response)
async def avatar(user_id: uuid.UUID, service: AuthDomain) -> Response:
    data = await service.avatar(user_id)
    return Response(
        content=data,
        media_type="image/webp",
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.post("/mfa/setup", response_model=MFAStartResponse, dependencies=[Depends(rate_limit_mfa)])
async def setup_mfa(
    body: MFAStartInput, service: AuthDomain, principal: CurrentPrincipal
) -> MFAStartResponse:
    return MFAStartResponse(
        provisioning_uri=await service.start_mfa(principal, body.password.get_secret_value())
    )


@router.post(
    "/mfa/confirm", response_model=MFAConfirmResponse, dependencies=[Depends(rate_limit_mfa)]
)
async def confirm_mfa(
    body: MFAConfirmInput, service: AuthDomain, principal: CurrentPrincipal
) -> MFAConfirmResponse:
    return MFAConfirmResponse(
        recovery_codes=await service.confirm_mfa(principal, body.code.get_secret_value())
    )
