from fastapi import APIRouter, BackgroundTasks, Depends, Response

from souplas.api.dependencies import (
    AuthDomain,
    CurrentPrincipal,
    rate_limit_mfa,
    rate_limit_request,
)
from souplas.domains.auth.mail import send_pending_mail
from souplas.schemas.auth import (
    EmailInput,
    LoginInput,
    MeResponse,
    MessageResponse,
    MFAConfirmInput,
    MFAConfirmResponse,
    MFAStartInput,
    MFAStartResponse,
    RefreshInput,
    RegisterInput,
    ResetPasswordInput,
    TokenInput,
    TokenResponse,
)

router = APIRouter(dependencies=[Depends(rate_limit_request)])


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
