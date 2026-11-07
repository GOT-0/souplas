import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from souplas.api.dependencies import AuthDomain, CurrentPrincipal
from souplas.schemas.auth import (
    PermissionResponse,
    RoleAssignmentResponse,
    RoleChangeInput,
    RoleResponse,
    UserAdminResponse,
)

router = APIRouter()


@router.post("/users/{user_id}/activate", status_code=204)
async def activate_user(
    user_id: uuid.UUID, service: AuthDomain, principal: CurrentPrincipal
) -> None:
    await service.activate_user(principal, user_id)


@router.get("/users", response_model=list[UserAdminResponse])
async def users(
    service: AuthDomain,
    principal: CurrentPrincipal,
    query: Annotated[str | None, Query(max_length=100)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[UserAdminResponse]:
    return await service.users(principal, query.strip() if query else None, limit, offset)


@router.get("/roles", response_model=list[RoleResponse])
async def roles(service: AuthDomain, principal: CurrentPrincipal) -> list[RoleResponse]:
    return [RoleResponse.model_validate(role) for role in await service.roles(principal)]


@router.get("/permissions", response_model=list[PermissionResponse])
async def permissions(service: AuthDomain, principal: CurrentPrincipal) -> list[PermissionResponse]:
    return [
        PermissionResponse.model_validate(permission)
        for permission in await service.permissions(principal)
    ]


@router.post("/users/{user_id}/roles", response_model=RoleAssignmentResponse, status_code=201)
async def assign_role(
    user_id: uuid.UUID, body: RoleChangeInput, service: AuthDomain, principal: CurrentPrincipal
) -> RoleAssignmentResponse:
    return RoleAssignmentResponse.model_validate(
        await service.change_role(principal, user_id, body.role_code)
    )


@router.post("/users/{user_id}/roles/revoke", response_model=RoleAssignmentResponse)
async def revoke_role(
    user_id: uuid.UUID, body: RoleChangeInput, service: AuthDomain, principal: CurrentPrincipal
) -> RoleAssignmentResponse:
    return RoleAssignmentResponse.model_validate(
        await service.change_role(principal, user_id, body.role_code, revoke=True)
    )
