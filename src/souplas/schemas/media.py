import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Language = Literal["fr", "ht", "en"]

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Credit = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
License = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
AltText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
Caption = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class MediaMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    title: Title
    credit: Credit
    license: License


class MediaResponse(MediaMetadata):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    uploaded_by: uuid.UUID
    content_type: str
    sha256: str
    size_bytes: int
    width: int
    height: int
    status: Literal["active", "archived"]
    version: int
    created_at: datetime
    updated_at: datetime
    archived_by: uuid.UUID | None
    archived_at: datetime | None


class MediaPlacement(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    expected_version: int = Field(ge=1)
    position: int = Field(ge=0, le=19)
    is_cover: bool = False
    alt_text: AltText
    caption: Caption | None = None


class MediaAttach(MediaPlacement):
    media_id: uuid.UUID
    language: Language


class AttachedMedia(BaseModel):
    media_id: uuid.UUID
    language: Language
    position: int
    is_cover: bool
    alt_text: str
    caption: str | None
    credit: str
    license: str
    content_type: str
    width: int
    height: int


class PublicMedia(AttachedMedia):
    url: str
