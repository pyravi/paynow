import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import Response

from app.api.deps import CtxDep, DbDep, Principal, require_permissions
from app.core.errors import Conflict, Forbidden
from app.modules.kyc import service
from app.modules.kyc.schemas import (
    KycCaseOut,
    KycCasePage,
    KycCommentIn,
    KycDraftIn,
    KycEvidenceOut,
    KycReviewIn,
    KycSubmitIn,
)

router = APIRouter(tags=["kyc"])

CanReadOwn = Annotated[Principal, Depends(require_permissions("kyc:read_own"))]
CanSubmitOwn = Annotated[Principal, Depends(require_permissions("kyc:submit_own"))]
CanSubmitForMerchant = Annotated[Principal, Depends(require_permissions("kyc:submit_for_merchant"))]
CanReview = Annotated[Principal, Depends(require_permissions("kyc:review"))]


def _merchant_id(principal: Principal) -> uuid.UUID:
    if principal.merchant_id is None:
        raise Forbidden("A merchant account is required")
    return principal.merchant_id


@router.get("/merchant/kyc", response_model=KycCaseOut | None)
def my_kyc(principal: CanReadOwn, db: DbDep) -> KycCaseOut | None:
    return service.get_latest(db, merchant_id=_merchant_id(principal))


@router.get("/admin/merchants/{merchant_id}/kyc", response_model=KycCaseOut | None)
def merchant_kyc(merchant_id: uuid.UUID, _: CanReview, db: DbDep) -> KycCaseOut | None:
    return service.get_latest(db, merchant_id=merchant_id)


@router.post("/admin/merchants/{merchant_id}/kyc", response_model=KycCaseOut)
def save_merchant_kyc_draft(
    merchant_id: uuid.UUID,
    body: KycDraftIn,
    principal: CanSubmitForMerchant,
    db: DbDep,
    ctx: CtxDep,
) -> KycCaseOut:
    return service.save_draft(db, actor=principal.user, merchant_id=merchant_id, data=body, ctx=ctx)


@router.post("/admin/merchants/{merchant_id}/kyc/{case_id}/evidence", response_model=KycEvidenceOut, status_code=201)
async def upload_merchant_kyc_evidence(
    merchant_id: uuid.UUID,
    case_id: uuid.UUID,
    principal: CanSubmitForMerchant,
    db: DbDep,
    ctx: CtxDep,
    document_type: Annotated[str, Form()],
    file: Annotated[UploadFile, File()],
) -> KycEvidenceOut:
    content = await file.read(service.MAX_EVIDENCE_BYTES + 1)
    if len(content) > service.MAX_EVIDENCE_BYTES:
        raise Conflict("Evidence files must not exceed 10 MB")
    evidence = service.upload_evidence(
        db,
        actor=principal.user,
        merchant_id=merchant_id,
        case_id=case_id,
        document_type=document_type,
        content_type=file.content_type or "",
        content=content,
        ctx=ctx,
    )
    return KycEvidenceOut.model_validate(evidence, from_attributes=True)


@router.post("/admin/merchants/{merchant_id}/kyc/{case_id}/submit", response_model=KycCaseOut)
def submit_merchant_kyc(
    merchant_id: uuid.UUID,
    case_id: uuid.UUID,
    body: KycSubmitIn,
    principal: CanSubmitForMerchant,
    db: DbDep,
    ctx: CtxDep,
) -> KycCaseOut:
    if not body.consent:
        raise Conflict("Consent is required before submitting KYC")
    return service.submit_case(
        db,
        actor=principal.user,
        merchant_id=merchant_id,
        case_id=case_id,
        consent_ip=ctx.ip,
        ctx=ctx,
    )


@router.post("/merchant/kyc", response_model=KycCaseOut)
def save_kyc_draft(body: KycDraftIn, principal: CanSubmitOwn, db: DbDep, ctx: CtxDep) -> KycCaseOut:
    return service.save_draft(db, actor=principal.user, merchant_id=_merchant_id(principal), data=body, ctx=ctx)


@router.post("/merchant/kyc/{case_id}/evidence", response_model=KycEvidenceOut, status_code=201)
async def upload_evidence(
    case_id: uuid.UUID,
    principal: CanSubmitOwn,
    db: DbDep,
    ctx: CtxDep,
    document_type: Annotated[str, Form()],
    file: Annotated[UploadFile, File()],
) -> KycEvidenceOut:
    content = await file.read(service.MAX_EVIDENCE_BYTES + 1)
    if len(content) > service.MAX_EVIDENCE_BYTES:
        raise Conflict("Evidence files must not exceed 10 MB")
    return KycEvidenceOut.model_validate(
        service.upload_evidence(
            db,
            actor=principal.user,
            merchant_id=_merchant_id(principal),
            case_id=case_id,
            document_type=document_type,
            content_type=file.content_type or "",
            content=content,
            ctx=ctx,
        ),
        from_attributes=True,
    )


@router.post("/merchant/kyc/{case_id}/submit", response_model=KycCaseOut)
def submit_kyc(
    case_id: uuid.UUID,
    body: KycSubmitIn,
    principal: CanSubmitOwn,
    db: DbDep,
    ctx: CtxDep,
) -> KycCaseOut:
    if not body.consent:
        raise Conflict("Consent is required before submitting KYC")
    return service.submit_case(
        db,
        actor=principal.user,
        merchant_id=_merchant_id(principal),
        case_id=case_id,
        consent_ip=ctx.ip,
        ctx=ctx,
    )


@router.get("/admin/kyc/cases", response_model=KycCasePage)
def list_kyc_cases(
    _: CanReview,
    db: DbDep,
    status: str | None = Query(None, pattern="^(DRAFT|PENDING|APPROVED|REJECTED)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> KycCasePage:
    items, total = service.list_cases(db, status=status, page=page, page_size=page_size)
    return KycCasePage(items=items, total=total, page=page, page_size=page_size)


@router.post("/admin/kyc/cases/{case_id}/review", response_model=KycCaseOut)
def review_kyc_case(
    case_id: uuid.UUID,
    body: KycReviewIn,
    principal: CanReview,
    db: DbDep,
    ctx: CtxDep,
) -> KycCaseOut:
    return service.review_case(
        db,
        actor=principal.user,
        case_id=case_id,
        decision=body.decision,
        reason=body.reason,
        ctx=ctx,
    )


@router.post("/admin/kyc/cases/{case_id}/comment", response_model=KycCaseOut)
def comment_kyc_case(
    case_id: uuid.UUID,
    body: KycCommentIn,
    principal: CanReview,
    db: DbDep,
    ctx: CtxDep,
) -> KycCaseOut:
    return service.comment_case(
        db,
        actor=principal.user,
        case_id=case_id,
        comment=body.comment,
        ctx=ctx,
    )


@router.get("/admin/kyc/evidence/{evidence_id}")
def download_kyc_evidence(evidence_id: uuid.UUID, principal: CanReview, db: DbDep, ctx: CtxDep) -> Response:
    evidence, content = service.get_evidence(db, actor=principal.user, evidence_id=evidence_id, ctx=ctx)
    return Response(
        content=content,
        media_type=evidence.content_type,
        headers={"Content-Disposition": f'attachment; filename="{evidence.filename}"'},
    )
