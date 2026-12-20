import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile

from app.api.deps import CtxDep, DbDep, Principal, require_permissions
from app.core.errors import Forbidden
from app.modules.funding import service
from app.modules.funding.schemas import (
    FundingMatchIn,
    FundingRequestIn,
    FundingRequestOut,
    FundingRequestPage,
    FundingReviewIn,
    StatementImportOut,
    StatementLinePage,
)

router = APIRouter(tags=["funding"])

CanRequestOwn = Annotated[Principal, Depends(require_permissions("funding:request_own"))]
CanReadOwn = Annotated[Principal, Depends(require_permissions("funding:read_own"))]
CanRead = Annotated[Principal, Depends(require_permissions("funding:read"))]
CanImport = Annotated[Principal, Depends(require_permissions("funding:import"))]
CanMatch = Annotated[Principal, Depends(require_permissions("funding:match"))]
CanReview = Annotated[Principal, Depends(require_permissions("funding:review"))]


def _merchant_id(principal: Principal) -> uuid.UUID:
    if principal.merchant_id is None:
        raise Forbidden("A merchant account is required")
    return principal.merchant_id


@router.post("/merchant/funding-requests", response_model=FundingRequestOut, status_code=201)
def create_funding_request(
    body: FundingRequestIn, principal: CanRequestOwn, db: DbDep, ctx: CtxDep
) -> FundingRequestOut:
    return service.create_request(db, actor=principal.user, merchant_id=_merchant_id(principal), data=body, ctx=ctx)


@router.get("/merchant/funding-requests", response_model=FundingRequestPage)
def my_funding_requests(
    principal: CanReadOwn,
    db: DbDep,
    status: str | None = Query(None, pattern="^(PENDING|MATCHED|APPROVED|REJECTED)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> FundingRequestPage:
    items, total = service.list_requests(
        db, merchant_id=_merchant_id(principal), status=status, page=page, page_size=page_size
    )
    return FundingRequestPage(items=items, total=total, page=page, page_size=page_size)


@router.post(
    "/merchant/funding-requests/{request_id}/evidence",
    response_model=FundingRequestOut,
    status_code=201,
)
async def upload_payment_evidence(
    request_id: uuid.UUID,
    principal: CanRequestOwn,
    db: DbDep,
    ctx: CtxDep,
    file: Annotated[UploadFile, File()],
) -> FundingRequestOut:
    content = await file.read(service.MAX_EVIDENCE_BYTES + 1)
    return service.upload_evidence(
        db,
        actor=principal.user,
        merchant_id=_merchant_id(principal),
        request_id=request_id,
        filename=file.filename or "payment-proof",
        content_type=file.content_type or "",
        content=content,
        ctx=ctx,
    )


@router.get("/admin/funding/requests", response_model=FundingRequestPage)
def funding_requests(
    _: CanRead,
    db: DbDep,
    status: str | None = Query(None, pattern="^(PENDING|MATCHED|APPROVED|REJECTED)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> FundingRequestPage:
    items, total = service.list_requests(db, merchant_id=None, status=status, page=page, page_size=page_size)
    return FundingRequestPage(items=items, total=total, page=page, page_size=page_size)


@router.get("/admin/funding/requests/{request_id}/evidence")
def download_payment_evidence(
    request_id: uuid.UUID,
    principal: CanRead,
    db: DbDep,
    ctx: CtxDep,
) -> Response:
    filename, content_type, content = service.get_evidence(
        db,
        actor=principal.user,
        request_id=request_id,
        ctx=ctx,
    )
    return Response(
        content=content,
        media_type=content_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/admin/funding/statement-imports", response_model=StatementImportOut, status_code=201)
async def import_bank_statement(
    principal: CanImport,
    db: DbDep,
    ctx: CtxDep,
    file: Annotated[UploadFile, File()],
) -> StatementImportOut:
    content = await file.read(service.MAX_STATEMENT_BYTES + 1)
    result = service.import_statement(
        db,
        actor=principal.user,
        filename=file.filename or "statement.csv",
        content=content,
        ctx=ctx,
    )
    return StatementImportOut.model_validate(result, from_attributes=True)


@router.get("/admin/funding/statement-lines", response_model=StatementLinePage)
def bank_statement_lines(
    _: CanRead,
    db: DbDep,
    status: str | None = Query(None, pattern="^(UNMATCHED|MATCHED|CREDITED|REJECTED)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> StatementLinePage:
    items, total = service.list_statement_lines(db, status=status, page=page, page_size=page_size)
    return StatementLinePage(items=items, total=total, page=page, page_size=page_size)


@router.post("/admin/funding/matches", response_model=FundingRequestOut)
def match_funding(body: FundingMatchIn, principal: CanMatch, db: DbDep, ctx: CtxDep) -> FundingRequestOut:
    return service.match_statement_line(
        db,
        actor=principal.user,
        request_id=body.funding_request_id,
        statement_line_id=body.statement_line_id,
        ctx=ctx,
    )


@router.post("/admin/funding/requests/{request_id}/approve", response_model=FundingRequestOut)
def approve_funding(request_id: uuid.UUID, principal: CanReview, db: DbDep, ctx: CtxDep) -> FundingRequestOut:
    return service.approve_request(db, actor=principal.user, request_id=request_id, ctx=ctx)


@router.post("/admin/funding/requests/{request_id}/reject", response_model=FundingRequestOut)
def reject_funding(
    request_id: uuid.UUID,
    body: FundingReviewIn,
    principal: CanReview,
    db: DbDep,
    ctx: CtxDep,
) -> FundingRequestOut:
    return service.reject_request(db, actor=principal.user, request_id=request_id, reason=body.reason, ctx=ctx)
