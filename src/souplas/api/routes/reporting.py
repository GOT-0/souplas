import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from souplas.api.dependencies import CurrentPrincipal, ReportingDomain
from souplas.models.reporting import ProposalStatus, ReportStatus
from souplas.schemas.reporting import (
    AssignmentInput,
    AssignmentResponse,
    EventResponse,
    ProposalDecision,
    ProposalInput,
    ProposalResponse,
    ProposalUpdate,
    ReportCreate,
    ReporterResponse,
    ReportResponse,
    ReportReview,
    ReportSummary,
    ReportUpdate,
    RevisionResponse,
    VersionInput,
)

router = APIRouter()
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]


@router.get("/reporters", response_model=list[ReporterResponse])
async def reporters(
    service: ReportingDomain,
    principal: CurrentPrincipal,
    limit: Limit = 20,
    offset: Offset = 0,
) -> list[ReporterResponse]:
    return await service.reporters(principal, limit, offset)


@router.get("/proposals", response_model=list[ProposalResponse])
async def proposals(
    service: ReportingDomain,
    principal: CurrentPrincipal,
    status: ProposalStatus | None = None,
    limit: Limit = 20,
    offset: Offset = 0,
) -> list[ProposalResponse]:
    return await service.list_proposals(principal, status, limit, offset)


@router.post("/proposals", response_model=ProposalResponse, status_code=201)
async def create_proposal(
    body: ProposalInput,
    service: ReportingDomain,
    principal: CurrentPrincipal,
) -> ProposalResponse:
    return await service.create_proposal(principal, body)


@router.get("/proposals/{proposal_id}", response_model=ProposalResponse)
async def proposal(
    proposal_id: uuid.UUID,
    service: ReportingDomain,
    principal: CurrentPrincipal,
) -> ProposalResponse:
    return await service.get_proposal(principal, proposal_id)


@router.put("/proposals/{proposal_id}", response_model=ProposalResponse)
async def update_proposal(
    proposal_id: uuid.UUID,
    body: ProposalUpdate,
    service: ReportingDomain,
    principal: CurrentPrincipal,
) -> ProposalResponse:
    return await service.update_proposal(principal, proposal_id, body)


@router.post("/proposals/{proposal_id}/submit", response_model=ProposalResponse)
async def submit_proposal(
    proposal_id: uuid.UUID,
    body: VersionInput,
    service: ReportingDomain,
    principal: CurrentPrincipal,
) -> ProposalResponse:
    return await service.submit_proposal(principal, proposal_id, body.expected_version)


@router.post("/proposals/{proposal_id}/decision", response_model=ProposalResponse)
async def decide_proposal(
    proposal_id: uuid.UUID,
    body: ProposalDecision,
    service: ReportingDomain,
    principal: CurrentPrincipal,
) -> ProposalResponse:
    return await service.decide_proposal(principal, proposal_id, body)


@router.post(
    "/proposals/{proposal_id}/assignments", response_model=ProposalResponse, status_code=201
)
async def assign_proposal(
    proposal_id: uuid.UUID,
    body: AssignmentInput,
    service: ReportingDomain,
    principal: CurrentPrincipal,
) -> ProposalResponse:
    return await service.reassign(principal, proposal_id, body)


@router.get("/proposals/{proposal_id}/assignments", response_model=list[AssignmentResponse])
async def assignments(
    proposal_id: uuid.UUID,
    service: ReportingDomain,
    principal: CurrentPrincipal,
) -> list[AssignmentResponse]:
    return await service.assignments(principal, proposal_id)


@router.get("/proposals/{proposal_id}/events", response_model=list[EventResponse])
async def events(
    proposal_id: uuid.UUID,
    service: ReportingDomain,
    principal: CurrentPrincipal,
    limit: Limit = 20,
    offset: Offset = 0,
) -> list[EventResponse]:
    return await service.events(principal, proposal_id, limit, offset)


@router.get("/reports", response_model=list[ReportSummary])
async def reports(
    service: ReportingDomain,
    principal: CurrentPrincipal,
    status: ReportStatus | None = None,
    limit: Limit = 20,
    offset: Offset = 0,
) -> list[ReportSummary]:
    return await service.list_reports(principal, status, limit, offset)


@router.post("/reports", response_model=ReportResponse, status_code=201)
async def create_report(
    body: ReportCreate,
    service: ReportingDomain,
    principal: CurrentPrincipal,
) -> ReportResponse:
    return await service.create_report(principal, body)


@router.get("/reports/{report_id}", response_model=ReportResponse)
async def report(
    report_id: uuid.UUID,
    service: ReportingDomain,
    principal: CurrentPrincipal,
) -> ReportResponse:
    return await service.get_report(principal, report_id)


@router.put("/reports/{report_id}", response_model=ReportResponse)
async def update_report(
    report_id: uuid.UUID,
    body: ReportUpdate,
    service: ReportingDomain,
    principal: CurrentPrincipal,
) -> ReportResponse:
    return await service.update_report(principal, report_id, body)


@router.post("/reports/{report_id}/submit", response_model=ReportResponse)
async def submit_report(
    report_id: uuid.UUID,
    body: VersionInput,
    service: ReportingDomain,
    principal: CurrentPrincipal,
) -> ReportResponse:
    return await service.submit_report(principal, report_id, body.expected_version)


@router.post("/reports/{report_id}/review", response_model=ReportResponse)
async def review_report(
    report_id: uuid.UUID,
    body: ReportReview,
    service: ReportingDomain,
    principal: CurrentPrincipal,
) -> ReportResponse:
    return await service.review_report(principal, report_id, body)


@router.get("/reports/{report_id}/revisions", response_model=list[RevisionResponse])
async def revisions(
    report_id: uuid.UUID,
    service: ReportingDomain,
    principal: CurrentPrincipal,
    limit: Limit = 20,
    offset: Offset = 0,
) -> list[RevisionResponse]:
    return await service.revisions(principal, report_id, limit, offset)
