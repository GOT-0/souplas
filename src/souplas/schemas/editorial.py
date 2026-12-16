import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from souplas.schemas.media import AltText, AttachedMedia, Caption, PublicMedia
from souplas.schemas.rich_text import RichDocument

Language = Literal["fr", "ht", "en"]
GeographicScope = Literal["regional", "national", "international"]
EditorialCategory = Literal[
    "vie-locale",
    "economie",
    "societe",
    "culture",
    "sport",
    "institutions",
    "politique",
    "editorial",
    "geopolitique",
    "technologie-numerique",
    "justice-securite",
    "sciences-recherche",
    "education",
    "sante",
    "environnement",
    "faits-marquants",
]
EditorialTopic = Literal[
    "editorial",
    "economie",
    "sport",
    "societe",
    "culture",
    "politique",
    "geopolitique",
    "education",
    "sante",
    "environnement",
    "technologie-numerique",
    "justice-securite",
    "sciences-recherche",
    "faits-marquants",
    "initiatives-citoyennes",
]
EditorialRubric = Literal[
    "editorial",
    "economie",
    "sport",
    "societe",
    "culture",
    "politique",
    "geopolitique",
    "education",
    "sante",
    "environnement",
    "technologie-numerique",
    "justice-securite",
    "sciences-recherche",
    "faits-marquants",
]
PublicationStatus = Literal[
    "draft", "submitted", "changes_requested", "rejected", "approved", "published", "withdrawn"
]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Excerpt = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
Body = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100000)]
DraftExcerpt = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]
DraftBody = Annotated[str, StringConstraints(strip_whitespace=True, max_length=100000)]
Slug = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=160, pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$"
    ),
]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class EditorialInput(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class RichContentFields(EditorialInput):
    body_document: RichDocument | None = None
    public_references: str = Field(default="", max_length=20000)
    references_document: RichDocument | None = None

    @model_validator(mode="after")
    def validate_references(self) -> "RichContentFields":
        if self.references_document is not None:
            if (
                self.references_document.images()
                or len(self.references_document.plain_text()) > 20000
            ):
                raise ValueError("Les références contiennent seulement du texte et des liens")
        return self


class TranslationContent(RichContentFields):
    slug: Slug
    title: Title
    excerpt: Excerpt
    body: Body


class TaxonomyInput(EditorialInput):
    geographic_scope: GeographicScope | None = None
    category: EditorialCategory | None = None
    topics: list[EditorialTopic] = Field(default_factory=list, max_length=15)
    country_code: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")
    department_code: str | None = Field(
        default=None, pattern=r"^HT-(AR|CE|GA|NI|ND|NE|NO|OU|SD|SE)$"
    )
    locality: str | None = Field(default=None, max_length=120)

    @model_validator(mode="after")
    def validate_taxonomy(self) -> "TaxonomyInput":
        if (self.geographic_scope is None) != (self.category is None):
            raise ValueError("Périmètre et catégorie doivent être renseignés ensemble")
        if self.geographic_scope == "regional" and (
            self.department_code is None or self.country_code not in (None, "HT")
        ):
            raise ValueError("Un département haïtien est requis pour un article régional")
        if self.geographic_scope == "national" and (
            self.department_code is not None
            or self.locality is not None
            or self.country_code not in (None, "HT")
        ):
            raise ValueError("Un article national est associé à Haïti sans subdivision")
        if self.geographic_scope == "international" and (
            self.country_code in (None, "HT") or self.department_code is not None
        ):
            raise ValueError("Un pays autre qu'Haïti est requis pour un article international")
        if self.geographic_scope is None and any(
            (self.country_code, self.department_code, self.locality)
        ):
            raise ValueError("La localisation exige un périmètre géographique")
        if self.category in {"vie-locale", "institutions"}:
            raise ValueError("Cette ancienne catégorie doit être remplacée")
        if len(self.topics) != len(set(self.topics)):
            raise ValueError("Les sujets doivent être uniques")
        if self.geographic_scope is None and self.topics:
            raise ValueError("Un périmètre est nécessaire pour associer des sujets")
        return self


class CoverMediaCreate(EditorialInput):
    media_id: uuid.UUID
    alt_text: AltText
    caption: Caption | None = None


class PublicationCreate(TaxonomyInput, RichContentFields):
    source_report_id: uuid.UUID | None = None
    language: Language
    title: Title
    slug: Slug | None = None
    excerpt: DraftExcerpt = ""
    body: DraftBody = ""
    cover_media: CoverMediaCreate | None = None

    @model_validator(mode="after")
    def validate_report_content(self) -> "PublicationCreate":
        if self.source_report_id is not None and not (self.slug and self.excerpt and self.body):
            raise ValueError("Depuis un rapport, renseignez le slug, le résumé et le contenu")
        if self.cover_media is not None and self.body_document is not None:
            if any(
                image["media_id"] == str(self.cover_media.media_id)
                for image in self.body_document.images()
            ):
                raise ValueError("La couverture doit être distincte des images insérées")
        return self


class VersionInput(EditorialInput):
    expected_version: int = Field(ge=1)


class ReleaseSelection(EditorialInput):
    language: Language
    approved_version: int = Field(ge=1)


class PublicationPublish(VersionInput):
    selections: list[ReleaseSelection] = Field(min_length=1, max_length=3)
    confirm_publication: Literal[True]

    @model_validator(mode="after")
    def unique_languages(self) -> "PublicationPublish":
        if len({item.language for item in self.selections}) != len(self.selections):
            raise ValueError("Chaque langue doit être sélectionnée une seule fois")
        return self


class TranslationPublish(VersionInput):
    approved_version: int = Field(ge=1)
    confirm_publication: Literal[True]


class TaxonomyUpdate(TaxonomyInput, VersionInput):
    geographic_scope: GeographicScope
    category: EditorialCategory


class SignatureUpdate(VersionInput):
    signature: Title
    reason: Reason


class TranslationCreate(TranslationContent, VersionInput):
    language: Language
    reason: Reason | None = None


class TranslationUpdate(VersionInput, RichContentFields):
    slug: Slug
    title: Title
    excerpt: DraftExcerpt
    body: DraftBody
    reason: Reason | None = None


class PublicationRestore(VersionInput):
    revision_version: int = Field(ge=1)
    reason: Reason


class PublicationReview(VersionInput):
    decision: Literal["approve", "request_changes", "reject"]
    reason: Reason | None = None


class TranslationAssignment(VersionInput):
    assigned_to: uuid.UUID
    source_version: int = Field(ge=1)
    instructions: str | None = Field(default=None, max_length=2000)
    due_at: datetime | None = None


class TranslationReview(VersionInput):
    decision: Literal["approve", "request_changes", "reject"]
    reason: Reason | None = None


class PublicationAction(VersionInput):
    reason: Reason


class DirectPublish(PublicationAction):
    confirm_exception: Literal[True]


class EditorialResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class WithdrawalCreate(PublicationAction):
    request_id: uuid.UUID


class WithdrawalDecision(PublicationAction):
    decision: Literal["accept", "refuse"]


class WithdrawalResponse(EditorialResponse):
    id: uuid.UUID
    publication_id: uuid.UUID
    public_version: int
    requested_by: uuid.UUID
    requested_at: datetime
    reason: str
    status: Literal["pending", "accepted", "refused"]
    decided_by: uuid.UUID | None
    decided_at: datetime | None
    decision_reason: str | None
    decision_public_version: int | None


class WithdrawalListItem(WithdrawalResponse):
    publication_title: str


class TranslationResponse(EditorialResponse):
    language: Language
    slug: str
    title: str
    excerpt: str
    body: str
    body_document: dict[str, Any] | None = None
    public_references: str = ""
    references_document: dict[str, Any] | None = None
    created_by: uuid.UUID
    updated_by: uuid.UUID
    created_at: datetime
    updated_at: datetime


class TranslationWorkflowResponse(EditorialResponse):
    language: Language
    status: PublicationStatus
    assigned_to: uuid.UUID | None = None
    source_version: int | None = None
    instructions: str | None = None
    due_at: datetime | None = None
    submitted_by: uuid.UUID | None = None
    approved_by: uuid.UUID | None = None
    approved_version: int | None = None
    published_version: int | None = None
    first_published_at: datetime | None = None
    published_at: datetime | None = None
    public_updated_at: datetime | None = None


class AssignedTranslationResponse(EditorialResponse):
    publication_id: uuid.UUID
    version: int
    translation: TranslationResponse
    reference: TranslationResponse
    workflow: TranslationWorkflowResponse
    media: list[AttachedMedia] = Field(default_factory=list)
    reference_media: list[AttachedMedia] = Field(default_factory=list)


class PublicationSummary(EditorialResponse):
    id: uuid.UUID
    title: str
    source_report_id: uuid.UUID | None
    source_report_version: int | None
    created_by: uuid.UUID
    original_language: Language
    signature: str | None = None
    first_published_at: datetime | None = None
    geographic_scope: GeographicScope | None = None
    category: EditorialCategory | None = None
    topics: list[EditorialTopic] = Field(default_factory=list)
    country_code: str | None = None
    department_code: str | None = None
    locality: str | None = None
    legacy_category: str | None = None
    geography_needs_review: bool = False
    status: PublicationStatus
    version: int
    created_at: datetime
    updated_at: datetime
    languages: list[Language]
    submitted_by: uuid.UUID | None = None
    approved_by: uuid.UUID | None = None
    published_version: int | None = None
    published_at: datetime | None = None


class PublicationResponse(PublicationSummary):
    translations: list[TranslationResponse]
    translation_workflows: list[TranslationWorkflowResponse] = Field(default_factory=list)
    media: list[AttachedMedia] = Field(default_factory=list)
    editor_display_name: str | None = None
    reporter_display_name: str | None = None


class RevisionResponse(EditorialResponse):
    version: int
    actor_id: uuid.UUID
    created_at: datetime
    snapshot: dict[str, Any]


class ReleaseLanguage(ReleaseSelection):
    title: str
    excerpt: str
    signature: str | None
    geographic_scope: GeographicScope | None
    category: EditorialCategory | None
    topics: list[EditorialTopic]
    country_code: str | None
    department_code: str | None
    locality: str | None
    public_references: str
    media_count: int
    source_version: int | None
    approved_at: datetime
    can_publish: bool
    warnings: list[str]


class ReleasedLanguage(BaseModel):
    language: Language
    published_version: int
    title: str


class PublicationReleasePlan(BaseModel):
    publication_id: uuid.UUID
    expected_version: int
    original_language: Language
    original_required: bool
    languages: list[ReleaseLanguage]
    published_languages: list[ReleasedLanguage]


class EventResponse(EditorialResponse):
    version: int
    actor_id: uuid.UUID
    action: str
    details: dict[str, Any]
    occurred_at: datetime


class EditorialNotification(BaseModel):
    publication_id: uuid.UUID
    version: int
    action: str
    language: Language | None = None
    occurred_at: datetime
    reason: str | None = None


class PublicPublicationSummary(BaseModel):
    id: uuid.UUID
    language: Language
    slug: str
    title: str
    excerpt: str
    geographic_scope: GeographicScope | None = None
    category: EditorialCategory | None = None
    topics: list[EditorialTopic] = Field(default_factory=list)
    country_code: str | None = None
    department_code: str | None = None
    locality: str | None = None
    continent: str | None = None
    published_at: datetime
    author_display_name: str | None = None
    public_updated_at: datetime | None = None
    publication_date_is_estimated: bool = False


class PublicPublicationCard(PublicPublicationSummary):
    author_display_name: str | None = None
    cover_media: PublicMedia | None = None


class HomepageSelectionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    version: int
    publication_ids: list[uuid.UUID]


class HomepageSelectionUpdate(BaseModel):
    expected_version: int = Field(ge=1)
    publication_ids: list[uuid.UUID] = Field(max_length=3)


class PublicPublicationPage(BaseModel):
    items: list[PublicPublicationCard]
    total: int
    limit: int
    offset: int


class PublicPublicationResponse(PublicPublicationSummary):
    body: str
    body_document: dict[str, Any] | None = None
    public_references: str = ""
    references_document: dict[str, Any] | None = None
    media: list[PublicMedia] = Field(default_factory=list)
    available_languages: dict[str, str] = Field(default_factory=dict)
