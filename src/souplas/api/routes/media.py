import uuid
from typing import Annotated

from fastapi import APIRouter, File, Form, Response, UploadFile

from souplas.api.dependencies import CurrentPrincipal, MediaDomain, PublicMediaDomain
from souplas.api.routes.editorial import Limit, Offset
from souplas.schemas.editorial import PublicationAction
from souplas.schemas.media import Credit, License, MediaMetadata, MediaResponse, Title

router = APIRouter()


@router.post("", response_model=MediaResponse, status_code=201)
async def upload(
    file: Annotated[UploadFile, File()],
    title: Annotated[Title, Form()],
    credit: Annotated[Credit, Form()],
    license: Annotated[License, Form()],
    service: MediaDomain,
    principal: CurrentPrincipal,
) -> MediaResponse:
    try:
        return await service.upload(
            principal, file, MediaMetadata(title=title, credit=credit, license=license)
        )
    finally:
        await file.close()


@router.get("", response_model=list[MediaResponse])
async def list_media(
    service: MediaDomain,
    principal: CurrentPrincipal,
    include_archived: bool = False,
    limit: Limit = 20,
    offset: Offset = 0,
) -> list[MediaResponse]:
    return await service.list_assets(principal, include_archived, limit, offset)


@router.get("/{media_id}", response_model=MediaResponse)
async def metadata(
    media_id: uuid.UUID, service: MediaDomain, principal: CurrentPrincipal
) -> MediaResponse:
    return await service.get(principal, media_id)


def image_response(data: bytes, content_type: str) -> Response:
    return Response(
        content=data,
        media_type=content_type,
        headers={
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": "inline",
            "Content-Security-Policy": "default-src 'none'; sandbox",
        },
    )


@router.get("/{media_id}/preview", response_class=Response)
async def preview(
    media_id: uuid.UUID, service: MediaDomain, principal: CurrentPrincipal
) -> Response:
    data, content_type = await service.preview(principal, media_id)
    return image_response(data, content_type)


@router.get("/{media_id}/content", response_class=Response)
async def public_content(media_id: uuid.UUID, service: PublicMediaDomain) -> Response:
    data, content_type = await service.content(media_id)
    return image_response(data, content_type)


@router.post("/{media_id}/archive", response_model=MediaResponse)
async def archive(
    media_id: uuid.UUID, body: PublicationAction, service: MediaDomain, principal: CurrentPrincipal
) -> MediaResponse:
    return await service.archive(principal, media_id, body)
