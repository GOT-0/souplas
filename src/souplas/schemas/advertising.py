import uuid
from datetime import datetime
from typing import Annotated, Any, Literal, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    StringConstraints,
    field_validator,
    model_validator,
)

from souplas.schemas.community import Language, Reason, VersionInput

Placement = Literal["homepage", "article", "sidebar"]
AdStatus = Literal["draft", "active", "paused", "archived"]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
AltText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class AdvertisementContent(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    advertiser_name: ShortText
    headline: ShortText
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] = ""
    destination_url: HttpUrl
    language: Language
    placement: Placement
    priority: int = Field(default=0, ge=0, le=100)
    media_id: uuid.UUID | None = None
    alt_text: AltText | None = None
    starts_at: AwareDatetime
    ends_at: AwareDatetime

    @field_validator("destination_url")
    @classmethod
    def safe_destination(cls, value: HttpUrl) -> HttpUrl:
        if (
            value.scheme != "https"
            or value.username
            or value.password
            or value.query
            or value.fragment
        ):
            raise ValueError("Utiliser une URL HTTPS sans identifiants, requete ni fragment.")
        return value

    @model_validator(mode="after")
    def schedule_image(self) -> Self:
        if self.ends_at <= self.starts_at:
            raise ValueError("La fin doit etre posterieure au debut.")
        if (self.media_id is None) != (self.alt_text is None):
            raise ValueError("Une image exige son texte alternatif.")
        return self


class AdvertisementUpdate(AdvertisementContent, VersionInput):
    pass


class AdvertisementAction(VersionInput):
    reason: Reason


class AdvertisementResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    created_by: uuid.UUID
    advertiser_name: str
    headline: str
    description: str
    destination_url: str
    language: Language
    placement: Placement
    priority: int
    media_id: uuid.UUID | None
    alt_text: str | None
    starts_at: datetime
    ends_at: datetime
    status: AdStatus
    version: int
    activated_by: uuid.UUID | None
    activated_at: datetime | None
    created_at: datetime
    updated_at: datetime


class AdvertisementImage(BaseModel):
    media_id: uuid.UUID
    url: str
    alt_text: str
    credit: str
    license: str
    width: int
    height: int
    content_type: str


class AdvertisementEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    actor_id: uuid.UUID
    version: int
    action: str
    details: dict[str, Any]
    occurred_at: datetime


class PublicAdvertisement(BaseModel):
    id: uuid.UUID
    version: int
    advertiser_name: str
    label: str
    headline: str
    description: str
    destination_url: str
    language: Language
    placement: Placement
    image: AdvertisementImage | None
